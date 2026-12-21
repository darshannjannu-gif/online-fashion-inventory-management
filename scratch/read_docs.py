import os
import re
import zipfile
import xml.etree.ElementTree as ET

def read_docx(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml_content = z.read('word/document.xml')
            tree = ET.fromstring(xml_content)
            paragraphs = []
            for p in tree.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
                texts = [node.text for node in p.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t') if node.text]
                if texts:
                    paragraphs.append(''.join(texts))
            return '\n'.join(paragraphs)
    except Exception as e:
        return f"Error reading {path}: {e}"

def read_doc_ole(path):
    try:
        with open(path, 'rb') as f:
            content = f.read()
        
        # Look for UTF-16LE strings (common in Word 97-2003 docs)
        matches = re.findall(b'(?:[\x20-\x7E]\x00){10,}', content)
        decoded = []
        for m in matches:
            t = m.decode('utf-16le', errors='ignore').strip()
            if len(t) > 20 and any(c.isalpha() for c in t):
                decoded.append(t)
        if decoded:
            return '\n'.join(decoded)
        
        # Fallback to Latin-1
        matches_ascii = re.findall(b'[\x20-\x7E]{20,}', content)
        for m in matches_ascii:
            t = m.decode('latin1', errors='ignore').strip()
            if len(t) > 25 and any(c.isalpha() for c in t):
                decoded.append(t)
        return '\n'.join(decoded)
    except Exception as e:
        return f"Error reading {path}: {e}"

print("=== S0_TEAM9_FINAL.docx (Full Outline) ===")
s0 = read_docx(r"C:\Users\darshhh\Desktop\oo\S0_TEAM9_FINAL.docx")
print("\n".join([line for line in s0.split("\n") if line.strip()][:40]))

print("\n=== Sprint 1 (Gate 2).docx (Full Sections) ===")
g2 = read_docx(r"C:\Users\darshhh\Desktop\oo\Sprint 1 (Gate 2).docx")
# Print section headers and key requirements
lines = [l for l in g2.split("\n") if l.strip()]
for idx, l in enumerate(lines):
    if any(k in l.lower() for k in ["engine", "requirement", "fr-", "table", "schema", "workflow", "use case"]):
        print(f"[{idx}] {l}")

print("\n=== S1_Team_9_final.doc (Extracted Text) ===")
s1 = read_doc_ole(r"C:\Users\darshhh\Desktop\oo\S1_Team_9_final.doc")
print(s1[:3000])
