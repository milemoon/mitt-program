
import os
from pypdf import PdfReader

def analyze_pdf(path):
    print(f"\n--- Analyzing {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        print(f"Pages: {len(reader.pages)}")
        
        for i, page in enumerate(reader.pages):
            print(f"\nPage {i+1}:")
            if "/Annots" in page:
                annots = page["/Annots"]
                print(f"  Found {len(annots)} annotations.")
                for j, a in enumerate(annots):
                    annot = a.get_object()
                    subtype = annot.get("/Subtype", "N/A")
                    contents = annot.get("/Contents", "N/A")
                    title = annot.get("/T", "N/A") # Author/Title
                    rect = annot.get("/Rect", "N/A")
                    ap = "/AP" in annot # Appearance stream
                    
                    # Check for custom data or IDs
                    has_id = "/NM" in annot # Name identifier
                    
                    print(f"    Annot {j+1}: Subtype={subtype}, T={title}, Contents={contents}, Rect={rect}, HasAP={ap}, HasNM={has_id}")
                    if ap:
                        # Sometimes IDs are hidden in the appearance stream dictionary
                        pass
            else:
                print("  No annotations found.")
                
            # Also check text
            text = page.extract_text()
            if text.strip():
                print(f"  Text found (first 50 chars): {text.strip()[:50]}...")
            else:
                print("  No text found in text layer.")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_pdf("stamps.pdf")
    analyze_pdf("prickad.pdf")
