"""
OCR Pipeline for e-GP TOR Management System
Handles automatic OCR processing of PDF files using Vision AI
"""

import os
import base64
from anthropic import Anthropic
from pdf2image import convert_from_path
from PIL import Image
import io
from typing import List, Dict, Tuple
from pathlib import Path
import json

class OCRPipeline:
    def __init__(self, api_key: str = None):
        """Initialize OCR pipeline with Anthropic API"""
        self.api_key = api_key or os.getenv('ANTHROPIC_API_KEY')
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY not found")
        
        self.client = Anthropic(api_key=self.api_key)
        self.model = "claude-3-5-sonnet-20241022"
    
    def pdf_to_images(self, pdf_path: str, max_pages: int = 10) -> List[Image.Image]:
        """Convert PDF pages to images"""
        print(f"📄 Converting PDF to images: {pdf_path}")
        
        try:
            images = convert_from_path(
                pdf_path,
                first_page=1,
                last_page=max_pages,
                dpi=200
            )
            print(f"✅ Converted {len(images)} pages")
            return images
        except Exception as e:
            print(f"❌ Error converting PDF: {e}")
            return []
    
    def image_to_base64(self, image: Image.Image) -> str:
        """Convert PIL Image to base64 string"""
        buffered = io.BytesIO()
        image.save(buffered, format="PNG")
        return base64.b64encode(buffered.getvalue()).decode('utf-8')
    
    def ocr_image(self, image: Image.Image) -> Tuple[str, float]:
        """OCR a single image using Claude Vision API"""
        try:
            # Convert image to base64
            image_base64 = self.image_to_base64(image)
            
            # Call Claude Vision API
            message = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": image_base64,
                                },
                            },
                            {
                                "type": "text",
                                "text": """กรุณาอ่านและแปลงข้อความทั้งหมดในภาพนี้เป็นข้อความ (OCR)
                                
กฎการแปลง:
1. อ่านข้อความภาษาไทยและภาษาอังกฤษทั้งหมด
2. รักษาโครงสร้างเอกสาร (หัวข้อ, ย่อหน้า, รายการ)
3. รักษาตาราง (ใช้ markdown table format)
4. ระบุตัวเลข, วันที่, งบประมาณให้ชัดเจน
5. ไม่ต้องเพิ่มคำอธิบายหรือความคิดเห็น แค่แปลงข้อความที่เห็น

ให้ผลลัพธ์เป็นข้อความที่อ่านได้เท่านั้น"""
                            }
                        ],
                    }
                ],
            )
            
            # Extract text from response
            ocr_text = message.content[0].text
            confidence = 0.95  # Claude typically has high confidence
            
            return ocr_text, confidence
            
        except Exception as e:
            print(f"❌ OCR error: {e}")
            return "", 0.0
    
    def process_pdf(self, pdf_path: str, max_pages: int = 10) -> List[Dict]:
        """Process entire PDF and return OCR results for all pages"""
        print(f"\n🔍 Processing PDF: {pdf_path}")
        
        # Convert PDF to images
        images = self.pdf_to_images(pdf_path, max_pages)
        
        if not images:
            print("❌ No images to process")
            return []
        
        # OCR each page
        results = []
        for page_num, image in enumerate(images, start=1):
            print(f"📖 OCR Page {page_num}/{len(images)}...")
            
            ocr_text, confidence = self.ocr_image(image)
            
            if ocr_text:
                results.append({
                    'page_number': page_num,
                    'text': ocr_text,
                    'confidence': confidence,
                    'char_count': len(ocr_text)
                })
                print(f"✅ Page {page_num}: {len(ocr_text)} characters")
            else:
                print(f"⚠️ Page {page_num}: OCR failed")
        
        print(f"\n✅ Completed: {len(results)}/{len(images)} pages")
        return results
    
    def extract_key_info(self, ocr_text: str) -> Dict:
        """Extract key information from OCR text using Claude"""
        try:
            message = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                messages=[
                    {
                        "role": "user",
                        "content": f"""จากข้อความต่อไปนี้ที่มาจากเอกสาร TOR (Terms of Reference) 
กรุณาดึงข้อมูลสำคัญออกมาในรูปแบบ JSON:

ข้อมูลที่ต้องการ:
- project_name: ชื่อโครงการ
- budget: งบประมาณ (ตัวเลขเท่านั้น)
- duration: ระยะเวลาดำเนินการ
- requirements: คุณสมบัติผู้เสนอราคา (array)
- scope_of_work: ขอบเขตงาน (สรุปสั้นๆ)
- contact: ข้อมูลติดต่อ

ข้อความ:
{ocr_text[:4000]}

ตอบเป็น JSON เท่านั้น ไม่ต้องมีคำอธิบายเพิ่มเติม"""
                    }
                ],
            )
            
            response_text = message.content[0].text
            
            # Try to parse JSON
            try:
                # Remove markdown code blocks if present
                if response_text.startswith('```'):
                    response_text = response_text.split('```')[1]
                    if response_text.startswith('json'):
                        response_text = response_text[4:]
                
                key_info = json.loads(response_text.strip())
                return key_info
            except:
                return {'raw_text': response_text}
                
        except Exception as e:
            print(f"❌ Key info extraction error: {e}")
            return {}


def test_ocr_pipeline():
    """Test OCR pipeline with downloaded TOR file"""
    # Initialize pipeline
    pipeline = OCRPipeline()
    
    # Test with downloaded TOR
    pdf_path = "/home/ubuntu/Downloads/TOR.pdf"
    
    if not os.path.exists(pdf_path):
        print(f"❌ File not found: {pdf_path}")
        return
    
    # Process first 3 pages
    results = pipeline.process_pdf(pdf_path, max_pages=3)
    
    # Save results
    output_file = "/home/ubuntu/ocr_test_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ Results saved to: {output_file}")
    
    # Extract key info from first page
    if results:
        print("\n🔍 Extracting key information...")
        key_info = pipeline.extract_key_info(results[0]['text'])
        
        key_info_file = "/home/ubuntu/ocr_key_info.json"
        with open(key_info_file, 'w', encoding='utf-8') as f:
            json.dump(key_info, f, ensure_ascii=False, indent=2)
        
        print(f"✅ Key info saved to: {key_info_file}")
        print(f"\n📊 Key Information:")
        print(json.dumps(key_info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    test_ocr_pipeline()
