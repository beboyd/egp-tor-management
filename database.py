"""
Database module for e-GP TOR Management System
Handles storage and retrieval of project data, PDFs, and OCR results
"""

import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional
import os

class TORDatabase:
    def __init__(self, db_path: str = "egp_tor.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database with required tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Projects table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_number TEXT UNIQUE NOT NULL,
                project_name TEXT NOT NULL,
                department TEXT,
                budget REAL,
                announce_date TEXT,
                method TEXT,
                status TEXT,
                keywords TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # ZIP files table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS zip_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER,
                download_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                extracted BOOLEAN DEFAULT 0,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        ''')
        
        # PDF files table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS pdf_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                zip_id INTEGER NOT NULL,
                project_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER,
                page_count INTEGER,
                file_type TEXT,
                ocr_completed BOOLEAN DEFAULT 0,
                ocr_date TIMESTAMP,
                FOREIGN KEY (zip_id) REFERENCES zip_files(id),
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        ''')
        
        # OCR results table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ocr_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pdf_id INTEGER NOT NULL,
                page_number INTEGER NOT NULL,
                ocr_text TEXT NOT NULL,
                confidence REAL,
                ocr_method TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (pdf_id) REFERENCES pdf_files(id)
            )
        ''')
        
        # Full-text search index
        cursor.execute('''
            CREATE VIRTUAL TABLE IF NOT EXISTS ocr_search USING fts5(
                pdf_id,
                page_number,
                content,
                tokenize='unicode61 remove_diacritics 0'
            )
        ''')
        
        # Search history table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS search_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                results_count INTEGER,
                search_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
        print(f"✅ Database initialized: {self.db_path}")
    
    def add_project(self, project_data: Dict) -> int:
        """Add a new project to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO projects 
            (project_number, project_name, department, budget, announce_date, method, status, keywords)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            project_data.get('project_number'),
            project_data.get('project_name'),
            project_data.get('department'),
            project_data.get('budget'),
            project_data.get('announce_date'),
            project_data.get('method'),
            project_data.get('status'),
            json.dumps(project_data.get('keywords', []))
        ))
        
        project_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return project_id
    
    def add_zip_file(self, project_id: int, filename: str, file_path: str, file_size: int) -> int:
        """Add ZIP file record"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO zip_files (project_id, filename, file_path, file_size)
            VALUES (?, ?, ?, ?)
        ''', (project_id, filename, file_path, file_size))
        
        zip_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return zip_id
    
    def add_pdf_file(self, zip_id: int, project_id: int, filename: str, 
                     file_path: str, file_size: int, page_count: int, file_type: str) -> int:
        """Add PDF file record"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO pdf_files 
            (zip_id, project_id, filename, file_path, file_size, page_count, file_type)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (zip_id, project_id, filename, file_path, file_size, page_count, file_type))
        
        pdf_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return pdf_id
    
    def add_ocr_result(self, pdf_id: int, page_number: int, ocr_text: str, 
                       confidence: float = 0.95, ocr_method: str = "Claude Vision AI"):
        """Add OCR result and update search index"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Add OCR result
        cursor.execute('''
            INSERT INTO ocr_results (pdf_id, page_number, ocr_text, confidence, ocr_method)
            VALUES (?, ?, ?, ?, ?)
        ''', (pdf_id, page_number, ocr_text, confidence, ocr_method))
        
        # Add to full-text search index
        cursor.execute('''
            INSERT INTO ocr_search (pdf_id, page_number, content)
            VALUES (?, ?, ?)
        ''', (pdf_id, page_number, ocr_text))
        
        # Update PDF file OCR status
        cursor.execute('''
            UPDATE pdf_files 
            SET ocr_completed = 1, ocr_date = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (pdf_id,))
        
        conn.commit()
        conn.close()
    
    def search_ocr_text(self, keyword: str, limit: int = 50) -> List[Dict]:
        """Full-text search in OCR results"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Log search
        cursor.execute('''
            INSERT INTO search_history (keyword) VALUES (?)
        ''', (keyword,))
        
        # Perform search
        cursor.execute('''
            SELECT 
                s.pdf_id,
                s.page_number,
                snippet(ocr_search, 2, '<mark>', '</mark>', '...', 50) as snippet,
                p.filename,
                p.file_path,
                pr.project_name,
                pr.project_number,
                pr.department,
                pr.budget
            FROM ocr_search s
            JOIN pdf_files p ON s.pdf_id = p.id
            JOIN projects pr ON p.project_id = pr.id
            WHERE ocr_search MATCH ?
            ORDER BY rank
            LIMIT ?
        ''', (keyword, limit))
        
        results = [dict(row) for row in cursor.fetchall()]
        
        # Update search results count
        cursor.execute('''
            UPDATE search_history 
            SET results_count = ?
            WHERE id = last_insert_rowid()
        ''', (len(results),))
        
        conn.commit()
        conn.close()
        
        return results
    
    def get_project_pdfs(self, project_id: int) -> List[Dict]:
        """Get all PDFs for a project"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM pdf_files WHERE project_id = ?
        ''', (project_id,))
        
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return results
    
    def get_pdf_ocr_text(self, pdf_id: int) -> str:
        """Get full OCR text for a PDF"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT ocr_text FROM ocr_results 
            WHERE pdf_id = ? 
            ORDER BY page_number
        ''', (pdf_id,))
        
        results = cursor.fetchall()
        conn.close()
        
        return "\n\n".join([row[0] for row in results])
    
    def get_statistics(self) -> Dict:
        """Get database statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        stats = {}
        
        cursor.execute('SELECT COUNT(*) FROM projects')
        stats['total_projects'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM zip_files')
        stats['total_zips'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM pdf_files')
        stats['total_pdfs'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM pdf_files WHERE ocr_completed = 1')
        stats['ocr_completed'] = cursor.fetchone()[0]
        
        cursor.execute('SELECT SUM(budget) FROM projects')
        stats['total_budget'] = cursor.fetchone()[0] or 0
        
        conn.close()
        
        return stats
    
    def get_all_projects(self, limit: int = 100) -> List[Dict]:
        """Get all projects"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM projects 
            ORDER BY created_at DESC 
            LIMIT ?
        ''', (limit,))
        
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return results


if __name__ == "__main__":
    # Test database
    db = TORDatabase()
    
    # Add test project
    project_id = db.add_project({
        'project_number': '68099494588',
        'project_name': 'จ้างเหมาบำรุงรักษาระบบ Video Conference และเว็บไซต์',
        'department': 'กรมการขนส่งทางบก',
        'budget': 9591300.00,
        'announce_date': '2025-10-01',
        'method': 'e-bidding',
        'status': 'ระหว่างดำเนินการ',
        'keywords': ['เว็บไซต์', 'Video Conference', 'IT']
    })
    
    print(f"✅ Test project added: ID {project_id}")
    
    # Show statistics
    stats = db.get_statistics()
    print(f"\n📊 Database Statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
