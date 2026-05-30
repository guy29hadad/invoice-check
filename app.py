from flask import Flask, render_template, request, jsonify, send_file
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import os
import io
import zipfile
import csv
from datetime import datetime

app = Flask(__name__)

# ============ CONFIG ============
SENDGRID_API_KEY = os.environ.get('SENDGRID_API_KEY', '')
SMTP_HOST = os.environ.get('SMTP_HOST', 'smtp.gmail.com')
SMTP_PORT = int(os.environ.get('SMTP_PORT', '587'))
SMTP_USER = os.environ.get('SMTP_USER', '')
SMTP_PASS = os.environ.get('SMTP_PASS', '')
FROM_EMAIL = os.environ.get('FROM_EMAIL', 'noreply@invoicecheck.co.il')

# ============ ROUTES ============
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/send-report', methods=['POST'])
def send_report():
    """Send ZIP report to accountant via email"""
    data = request.json
    email = data.get('email', '')
    invoices = data.get('invoices', [])
    business = data.get('business', 'כל העסקים')

    if not email or '@' not in email:
        return jsonify({'error': 'מייל לא תקין'}), 400

    if not invoices:
        return jsonify({'error': 'אין חשבוניות לשליחה'}), 400

    # Create ZIP in memory
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        # Add CSV summary
        csv_buffer = io.StringIO()
        writer = csv.writer(csv_buffer)
        writer.writerow(['ספק', 'מספר מסמך', 'תאריך', 'סוג', 'לפני מע"מ', 'מע"מ', 'סה"כ', 'עסק'])

        for inv in invoices:
            writer.writerow([
                inv.get('supplier', ''),
                inv.get('num', ''),
                inv.get('date', ''),
                inv.get('type', ''),
                inv.get('before', 0),
                inv.get('vat', 0),
                inv.get('total', 0),
                inv.get('business', ''),
            ])

        zf.writestr('סיכום_חשבוניות.csv', csv_buffer.getvalue())

        # Add invoice images as placeholders
        for inv in invoices:
            img_path = os.path.join(app.static_folder, os.path.basename(inv.get('img', '')))
            if os.path.exists(img_path):
                zf.write(img_path, f"{inv.get('supplier', 'unknown')} - {inv.get('num', '')}.jpg")

    zip_buffer.seek(0)

    # Try to send email
    email_sent = False
    if SMTP_USER and SMTP_PASS:
        try:
            msg = MIMEMultipart()
            msg['From'] = FROM_EMAIL
            msg['To'] = email
            msg['Subject'] = f'דוח חשבוניות — {business} — {datetime.now().strftime("%d/%m/%Y")}'

            body = f"""שלום,

מצורף דוח חשבוניות עבור {business}.
הדוח כולל {len(invoices)} חשבוניות.

סה"כ כולל מע"מ: ₪ {sum(i.get('total', 0) for i in invoices):,}
סה"כ מע"מ: ₪ {sum(i.get('vat', 0) for i in invoices):,}

בברכה,
InvoiceCheck
"""
            msg.attach(MIMEText(body, 'plain', 'utf-8'))

            attachment = MIMEBase('application', 'zip')
            zip_buffer.seek(0)
            attachment.set_payload(zip_buffer.read())
            encoders.encode_base64(attachment)
            attachment.add_header('Content-Disposition', f'attachment; filename="invoices_{datetime.now().strftime("%Y%m%d")}.zip"')
            msg.attach(attachment)

            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
                server.send_message(msg)

            email_sent = True
        except Exception as e:
            print(f"Email error: {e}")

    return jsonify({
        'success': True,
        'email_sent': email_sent,
        'message': 'הדוח נשלח בהצלחה!' if email_sent else 'הדוח נוצר. שליחת מייל תופעל לאחר הגדרת SMTP.',
        'count': len(invoices),
    })

@app.route('/api/download-report', methods=['POST'])
def download_report():
    """Download ZIP report directly"""
    data = request.json
    invoices = data.get('invoices', [])
    business = data.get('business', 'דוח')

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        # CSV summary
        csv_buffer = io.StringIO()
        writer = csv.writer(csv_buffer)
        writer.writerow(['ספק', 'מספר מסמך', 'תאריך', 'סוג', 'לפני מע"מ', 'מע"מ', 'סה"כ', 'עסק'])
        for inv in invoices:
            writer.writerow([inv.get('supplier',''), inv.get('num',''), inv.get('date',''), inv.get('type',''), inv.get('before',0), inv.get('vat',0), inv.get('total',0), inv.get('business','')])
        zf.writestr('סיכום_חשבוניות.csv', csv_buffer.getvalue())

        for inv in invoices:
            img_path = os.path.join(app.static_folder, os.path.basename(inv.get('img', '')))
            if os.path.exists(img_path):
                zf.write(img_path, f"{inv.get('supplier','unknown')} - {inv.get('num','')}.jpg")

    zip_buffer.seek(0)
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'חשבוניות_{business}_{datetime.now().strftime("%Y%m%d")}.zip'
    )

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
