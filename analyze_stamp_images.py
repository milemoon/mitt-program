
import os
from pypdf import PdfReader
import hashlib

def get_image_hashes(annot):
    ap = annot.get("/AP")
    if not ap: return []
    n = ap.get("/N")
    if not n: return []
    n_obj = n.get_object()
    
    hashes = []
    res = n_obj.get("/Resources")
    if res:
        xobj = res.get("/XObject")
        if xobj:
            for name in xobj:
                obj = xobj[name].get_object()
                if obj.get("/Subtype") == "/Image":
                    try:
                        data = obj.get_data()
                        h = hashlib.md5(data).hexdigest()
                        hashes.append(f"{name}:img_{h[:8]}")
                    except:
                        hashes.append(f"{name}:img_err")
                elif obj.get("/Subtype") == "/Form":
                    # Recursively check forms
                    pass
    return hashes

def analyze_stamps_images(path):
    print(f"\n--- Image Analysis: {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        for i, page in enumerate(reader.pages):
            if "/Annots" in page:
                annots = page["/Annots"]
                for j, a in enumerate(annots):
                    annot = a.get_object()
                    if annot.get("/Subtype") == "/Stamp":
                        contents = annot.get("/Contents", "N/A")
                        img_hashes = get_image_hashes(annot)
                        print(f"Page {i+1} Stamp {j+1}: Contents='{contents}', Images={img_hashes}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_stamps_images("stamps.pdf")
    analyze_stamps_images("prickad.pdf")
