
import os
from pypdf import PdfReader

def analyze_ap_content(path):
    print(f"\n--- AP Content Analysis: {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        for i, page in enumerate(reader.pages):
            if "/Annots" in page:
                annots = page["/Annots"]
                for j, a in enumerate(annots):
                    annot = a.get_object()
                    if annot.get("/Subtype") == "/Stamp":
                        contents = annot.get("/Contents", "N/A")
                        ap = annot.get("/AP")
                        if ap:
                            n = ap.get("/N")
                            if n:
                                n_obj = n.get_object()
                                try:
                                    data = n_obj.get_data()
                                    print(f"Page {i+1} Stamp {j+1} ({contents}): {data}")
                                except:
                                    pass
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_ap_content("stamps.pdf")
    analyze_ap_content("prickad.pdf")
