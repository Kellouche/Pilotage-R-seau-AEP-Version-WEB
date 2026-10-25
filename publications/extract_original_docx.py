"""
Extract content from original HydroPilot_IC-TWEP_Submission.docx
and merge with updated manuscript
"""

from docx import Document
from pathlib import Path

INPUT_FILE = Path("HydroPilot_IC-TWEP_Submission.docx")
OUTPUT_FILE = Path("projects/AKID_LOTFI13_manuscript/HydroPilot_AKID_LOTFI13_Manuscript_v3.docx")

def extract_original_content():
    """Extract key sections from original document."""
    
    doc = Document(str(INPUT_FILE))
    
    extracted = {
        'introduction': [],
        'methodology': [],
        'conclusion': [],
        'references': [],
        'citations_in_text': [],
    }
    
    current_section = None
    
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
            
        # Detect sections
        lower = text.lower()
        if 'introduction' in lower or lower.startswith('1.'):
            current_section = 'introduction'
        elif 'méthodes' in lower or 'methods' in lower or lower.startswith('2.'):
            current_section = 'methodology'
        elif 'conclusion' in lower or lower.startswith('5.'):
            current_section = 'conclusion'
        elif 'références' in lower or 'references' in lower or lower.startswith('7.'):
            current_section = 'references'
        
        if current_section == 'introduction' and len(text) > 50:
            extracted['introduction'].append(text)
        elif current_section == 'methodology' and len(text) > 50:
            extracted['methodology'].append(text)
        elif current_section == 'conclusion' and len(text) > 50:
            extracted['conclusion'].append(text)
        elif current_section == 'references':
            if text.startswith('[') or text.replace('.', '').replace(',', '').replace('(', '').replace(')', '').strip()[0].isdigit():
                extracted['references'].append(text)
            elif text and len(text) > 10:
                extracted['references'].append(text)
    
    # Extract any citations in text
    for para in doc.paragraphs:
        text = para.text
        if '[' in text and ']' in text:
            extracted['citations_in_text'].append(text)
    
    return extracted

def create_merged_manuscript():
    """Create merged manuscript with original content."""
    
    print("Extracting original document content...")
    original = extract_original_content()
    
    print(f"Found {len(original['introduction'])} intro paragraphs")
    print(f"Found {len(original['methodology'])} method paragraphs")
    print(f"Found {len(original['conclusion'])} conclusion paragraphs")
    print(f"Found {len(original['references'])} references")
    
    # Print first few items for verification
    print("\n=== REFERENCES ===")
    for ref in original['references'][:10]:
        print(f"  {ref[:80]}...")
    
    print("\n=== CITATIONS IN TEXT ===")
    for cit in original['citations_in_text'][:5]:
        print(f"  {cit[:80]}...")
    
    return original

if __name__ == "__main__":
    result = create_merged_manuscript()
    print("\nExtraction complete!")