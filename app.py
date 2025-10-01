"""
Flask Web Application for e-GP TOR Management System
Provides web interface for viewing PDFs and searching OCR results
"""

from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
from database import TORDatabase
from ocr_pipeline import OCRPipeline
import os
import zipfile
from pathlib import Path
import json
from datetime import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = '/home/ubuntu/egp_downloads'
app.config['EXTRACTED_FOLDER'] = '/home/ubuntu/egp_extracted'
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max file size

# Initialize database and OCR pipeline
db = TORDatabase('/home/ubuntu/egp_system/egp_tor.db')
ocr_pipeline = None

try:
    ocr_pipeline = OCRPipeline()
except:
    print("⚠️ OCR Pipeline not initialized (ANTHROPIC_API_KEY missing)")


@app.route('/')
def index():
    """Home page with project list"""
    stats = db.get_statistics()
    projects = db.get_all_projects(limit=50)
    return render_template('index.html', stats=stats, projects=projects)


@app.route('/api/projects')
def api_projects():
    """API endpoint for projects list"""
    projects = db.get_all_projects(limit=100)
    return jsonify(projects)


@app.route('/api/project/<int:project_id>')
def api_project_detail(project_id):
    """API endpoint for project details"""
    pdfs = db.get_project_pdfs(project_id)
    return jsonify(pdfs)


@app.route('/api/search')
def api_search():
    """API endpoint for full-text search"""
    keyword = request.args.get('q', '')
    limit = int(request.args.get('limit', 50))
    
    if not keyword:
        return jsonify({'error': 'No keyword provided'}), 400
    
    results = db.search_ocr_text(keyword, limit)
    return jsonify({
        'keyword': keyword,
        'count': len(results),
        'results': results
    })


@app.route('/api/pdf/<int:pdf_id>')
def api_pdf_detail(pdf_id):
    """API endpoint for PDF details and OCR text"""
    conn = db.db_path
    import sqlite3
    conn = sqlite3.connect(db.db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM pdf_files WHERE id = ?', (pdf_id,))
    pdf_data = dict(cursor.fetchone())
    
    cursor.execute('''
        SELECT page_number, ocr_text, confidence 
        FROM ocr_results 
        WHERE pdf_id = ? 
        ORDER BY page_number
    ''', (pdf_id,))
    
    ocr_pages = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify({
        'pdf': pdf_data,
        'ocr_pages': ocr_pages
    })


@app.route('/api/statistics')
def api_statistics():
    """API endpoint for database statistics"""
    stats = db.get_statistics()
    return jsonify(stats)


@app.route('/pdf/<int:pdf_id>')
def view_pdf(pdf_id):
    """View PDF file"""
    import sqlite3
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()
    
    cursor.execute('SELECT file_path, filename FROM pdf_files WHERE id = ?', (pdf_id,))
    result = cursor.fetchone()
    conn.close()
    
    if not result:
        return "PDF not found", 404
    
    file_path, filename = result
    
    if not os.path.exists(file_path):
        return "File not found on disk", 404
    
    return send_file(file_path, mimetype='application/pdf', as_attachment=False)


@app.route('/download/<int:pdf_id>')
def download_pdf(pdf_id):
    """Download PDF file"""
    import sqlite3
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()
    
    cursor.execute('SELECT file_path, filename FROM pdf_files WHERE id = ?', (pdf_id,))
    result = cursor.fetchone()
    conn.close()
    
    if not result:
        return "PDF not found", 404
    
    file_path, filename = result
    
    if not os.path.exists(file_path):
        return "File not found on disk", 404
    
    return send_file(file_path, as_attachment=True, download_name=filename)


@app.route('/upload', methods=['POST'])
def upload_zip():
    """Upload and process ZIP file"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not file.filename.endswith('.zip'):
        return jsonify({'error': 'Only ZIP files allowed'}), 400
    
    # Save ZIP file
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    zip_path = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
    file.save(zip_path)
    
    # Get project info from form
    project_data = {
        'project_number': request.form.get('project_number', 'UNKNOWN'),
        'project_name': request.form.get('project_name', 'Unknown Project'),
        'department': request.form.get('department', ''),
        'budget': float(request.form.get('budget', 0)),
        'announce_date': request.form.get('announce_date', ''),
        'method': request.form.get('method', ''),
        'status': request.form.get('status', ''),
        'keywords': request.form.get('keywords', '').split(',')
    }
    
    # Add to database
    project_id = db.add_project(project_data)
    zip_id = db.add_zip_file(project_id, file.filename, zip_path, os.path.getsize(zip_path))
    
    # Extract ZIP
    extract_path = os.path.join(app.config['EXTRACTED_FOLDER'], f"project_{project_id}")
    os.makedirs(extract_path, exist_ok=True)
    
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_path)
        
        # Find all PDF files
        pdf_files = list(Path(extract_path).rglob('*.pdf'))
        
        for pdf_file in pdf_files:
            pdf_size = pdf_file.stat().st_size
            
            # Add to database
            pdf_id = db.add_pdf_file(
                zip_id=zip_id,
                project_id=project_id,
                filename=pdf_file.name,
                file_path=str(pdf_file),
                file_size=pdf_size,
                page_count=0,  # Will be updated during OCR
                file_type='TOR' if 'TOR' in pdf_file.name.upper() else 'OTHER'
            )
        
        return jsonify({
            'success': True,
            'project_id': project_id,
            'zip_id': zip_id,
            'pdf_count': len(pdf_files),
            'message': f'Uploaded and extracted {len(pdf_files)} PDF files'
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/process/<int:pdf_id>', methods=['POST'])
def process_pdf_ocr(pdf_id):
    """Process PDF with OCR"""
    if not ocr_pipeline:
        return jsonify({'error': 'OCR pipeline not available'}), 500
    
    import sqlite3
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()
    
    cursor.execute('SELECT file_path, filename FROM pdf_files WHERE id = ?', (pdf_id,))
    result = cursor.fetchone()
    conn.close()
    
    if not result:
        return jsonify({'error': 'PDF not found'}), 404
    
    file_path, filename = result
    
    if not os.path.exists(file_path):
        return jsonify({'error': 'File not found on disk'}), 404
    
    try:
        # Process PDF
        max_pages = int(request.form.get('max_pages', 10))
        results = ocr_pipeline.process_pdf(file_path, max_pages)
        
        # Save to database
        for result in results:
            db.add_ocr_result(
                pdf_id=pdf_id,
                page_number=result['page_number'],
                ocr_text=result['text'],
                confidence=result['confidence']
            )
        
        return jsonify({
            'success': True,
            'pdf_id': pdf_id,
            'pages_processed': len(results),
            'message': f'OCR completed for {len(results)} pages'
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/search')
def search_page():
    """Search page"""
    keyword = request.args.get('q', '')
    results = []
    
    if keyword:
        results = db.search_ocr_text(keyword, limit=50)
    
    return render_template('search.html', keyword=keyword, results=results)


if __name__ == '__main__':
    # Create necessary directories
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['EXTRACTED_FOLDER'], exist_ok=True)
    os.makedirs('/home/ubuntu/egp_system/templates', exist_ok=True)
    os.makedirs('/home/ubuntu/egp_system/static', exist_ok=True)
    
    print("🚀 Starting e-GP TOR Management System...")
    print("📊 Database:", db.db_path)
    print("📁 Upload folder:", app.config['UPLOAD_FOLDER'])
    print("📂 Extracted folder:", app.config['EXTRACTED_FOLDER'])
    print("\n✅ Server ready at http://localhost:5000")
    
    app.run(host='0.0.0.0', port=5000, debug=True)
