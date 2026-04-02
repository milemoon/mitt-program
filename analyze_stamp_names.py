
import os
from pypdf import PdfReader

def analyze_stamp_names(path):
    print(f"\n--- Stamp Name Analysis: {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        for i, page in enumerate(reader.pages):
            if "/Annots" in page:
                annots = page["/Annots"]
                for j, a in enumerate(annots):
                    annot = a.get_object()
                    if annot.get("/Subtype") == "/Stamp":
                        subj = annot.get("/Subj", "N/A")
                        name = annot.get("/Name", "N/A")
                        contents = annot.get("/Contents", "N/A")
                        print(f"P{i+1}S{j+1}: Subj={subj}, Name={name}, Contents={contents}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_stamp_names("stamps.pdf")
    analyze_stamp_names("prickad.pdf")
