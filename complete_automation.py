"""
Complete Automation Script for e-GP TOR Management System
Downloads ZIP files, extracts PDFs, performs OCR, and stores in database
"""

import os
import sys
import zipfile
from pathlib import Path
from datetime import datetime
import time

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from database import TORDatabase
from ocr_pipeline import OCRPipeline

class CompleteAutomation:
    def __init__(self, db_path='egp_tor.db'):
        """Initialize automation system"""
        self.db = TORDatabase(db_path)
        self.ocr = OCRPipeline()
        self.base_dir = Path('/home/ubuntu/egp_downloads')
        self.extract_dir = Path('/home/ubuntu/egp_extracted')
        
        # Create directories
        self.base_dir.mkdir(exist_ok=True)
        self.extract_dir.mkdir(exist_ok=True)
        
        print("✅ Complete Automation System initialized")
    
    def process_zip_file(self, zip_path: str, project_data: dict, max_pages_per_pdf: int = 10):
        """Process a ZIP file completely: extract, OCR, store"""
        print(f"\n{'='*80}")
        print(f"🚀 Processing ZIP file: {zip_path}")
        print(f"{'='*80}\n")
        
        zip_path = Path(zip_path)
        
        if not zip_path.exists():
            print(f"❌ File not found: {zip_path}")
            return None
        
        # Step 1: Add project to database
        print("📝 Step 1: Adding project to database...")
        project_id = self.db.add_project(project_data)
        print(f"✅ Project added: ID {project_id}")
        
        # Step 2: Add ZIP file record
        print("\n📦 Step 2: Recording ZIP file...")
        zip_id = self.db.add_zip_file(
            project_id=project_id,
            filename=zip_path.name,
            file_path=str(zip_path),
            file_size=zip_path.stat().st_size
        )
        print(f"✅ ZIP recorded: ID {zip_id}")
        
        # Step 3: Extract ZIP file
        print("\n📂 Step 3: Extracting ZIP file...")
        extract_path = self.extract_dir / f"project_{project_id}"
        extract_path.mkdir(exist_ok=True)
        
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_path)
            print(f"✅ Extracted to: {extract_path}")
        except Exception as e:
            print(f"❌ Extraction failed: {e}")
            return None
        
        # Step 4: Find all PDF files
        print("\n🔍 Step 4: Finding PDF files...")
        pdf_files = list(extract_path.rglob('*.pdf'))
        print(f"✅ Found {len(pdf_files)} PDF files")
        
        if not pdf_files:
            print("⚠️ No PDF files found in ZIP")
            return project_id
        
        # Step 5: Process each PDF
        print(f"\n📄 Step 5: Processing {len(pdf_files)} PDF files...")
        
        for idx, pdf_file in enumerate(pdf_files, 1):
            print(f"\n{'─'*80}")
            print(f"📄 Processing PDF {idx}/{len(pdf_files)}: {pdf_file.name}")
            print(f"{'─'*80}")
            
            try:
                # Determine file type
                file_type = 'TOR' if 'TOR' in pdf_file.name.upper() else 'OTHER'
                
                # Add PDF to database
                pdf_id = self.db.add_pdf_file(
                    zip_id=zip_id,
                    project_id=project_id,
                    filename=pdf_file.name,
                    file_path=str(pdf_file),
                    file_size=pdf_file.stat().st_size,
                    page_count=0,  # Will be updated
                    file_type=file_type
                )
                print(f"✅ PDF recorded: ID {pdf_id}")
                
                # Perform OCR
                print(f"\n🔍 Starting OCR (max {max_pages_per_pdf} pages)...")
                ocr_results = self.ocr.process_pdf(str(pdf_file), max_pages=max_pages_per_pdf)
                
                if not ocr_results:
                    print("⚠️ OCR produced no results")
                    continue
                
                # Store OCR results
                print(f"\n💾 Storing OCR results...")
                for result in ocr_results:
                    self.db.add_ocr_result(
                        pdf_id=pdf_id,
                        page_number=result['page_number'],
                        ocr_text=result['text'],
                        confidence=result['confidence']
                    )
                
                print(f"✅ Stored OCR for {len(ocr_results)} pages")
                
                # Small delay to avoid API rate limits
                time.sleep(1)
                
            except Exception as e:
                print(f"❌ Error processing {pdf_file.name}: {e}")
                continue
        
        # Step 6: Show summary
        print(f"\n{'='*80}")
        print("✅ PROCESSING COMPLETE!")
        print(f"{'='*80}")
        print(f"📊 Summary:")
        print(f"  - Project ID: {project_id}")
        print(f"  - ZIP ID: {zip_id}")
        print(f"  - PDFs processed: {len(pdf_files)}")
        print(f"  - Extract location: {extract_path}")
        
        stats = self.db.get_statistics()
        print(f"\n📈 Database Statistics:")
        print(f"  - Total projects: {stats['total_projects']}")
        print(f"  - Total PDFs: {stats['total_pdfs']}")
        print(f"  - OCR completed: {stats['ocr_completed']}")
        print(f"  - Total budget: {stats['total_budget']:,.2f} บาท")
        
        return project_id
    
    def process_existing_zip(self, zip_filename: str):
        """Process existing ZIP file in downloads folder"""
        zip_path = self.base_dir / zip_filename
        
        if not zip_path.exists():
            print(f"❌ File not found: {zip_path}")
            return None
        
        # Extract project number from filename
        project_number = zip_filename.split('_')[0]
        
        # Create default project data
        project_data = {
            'project_number': project_number,
            'project_name': f'โครงการ {project_number}',
            'department': 'ไม่ระบุ',
            'budget': 0.0,
            'announce_date': datetime.now().strftime('%Y-%m-%d'),
            'method': 'e-bidding',
            'status': 'ระหว่างดำเนินการ',
            'keywords': []
        }
        
        return self.process_zip_file(str(zip_path), project_data)


def main():
    """Main function"""
    print("🚀 e-GP Complete Automation System")
    print("="*80)
    
    # Initialize system
    automation = CompleteAutomation()
    
    # Process the downloaded ZIP file
    zip_file = "68099494588_23092568.zip"
    zip_path = f"/home/ubuntu/Downloads/{zip_file}"
    
    if not os.path.exists(zip_path):
        print(f"❌ ZIP file not found: {zip_path}")
        print("\nPlease ensure the ZIP file is downloaded first.")
        return
    
    # Project data
    project_data = {
        'project_number': '68099494588',
        'project_name': 'จ้างเหมาบำรุงรักษาและซ่อมแซมแก้ไขระบบคอมพิวเตอร์ พร้อมอุปกรณ์สื่อสารการประชุมทางไกลผ่านระบบวิดีโอ (Video Conference) และเว็บไซต์ของกรมการขนส่งทางบก',
        'department': 'กรมการขนส่งทางบก',
        'budget': 9591300.00,
        'announce_date': '2025-10-01',
        'method': 'ประกวดราคาอิเล็กทรอนิกส์ (e-bidding)',
        'status': 'ระหว่างดำเนินการ',
        'keywords': ['เว็บไซต์', 'Video Conference', 'บำรุงรักษา', 'IT']
    }
    
    # Process
    project_id = automation.process_zip_file(zip_path, project_data, max_pages_per_pdf=5)
    
    if project_id:
        print(f"\n✅ SUCCESS! Project ID: {project_id}")
        print(f"\n🌐 You can now:")
        print(f"  1. Start web server: python3 app.py")
        print(f"  2. Visit: http://localhost:5000")
        print(f"  3. Search for keywords in OCR results")
    else:
        print("\n❌ Processing failed")


if __name__ == "__main__":
    main()
