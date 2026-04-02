
import os
from pypdf import PdfReader

def analyze_obj_ids(path):
    print(f"\n--- Object ID Analysis: {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        for i, page in enumerate(reader.pages):
            if "/Annots" in page:
                annots = page["/Annots"]
                for j, a in enumerate(annots):
                    annot = a.get_object()
                    if annot.get("/Subtype") == "/Stamp":
                        ap = annot.get("/AP")
                        if ap:
                            n = ap.get("/N")
                            if n:
                                n_obj = n.get_object()
                                res = n_obj.get("/Resources")
                                if res:
                                    xobj = res.get("/XObject")
                                    if xobj:
                                        for name in xobj:
                                            obj_id = xobj[name].idnum
                                            print(f"P{i+1}S{j+1} {name} -> ObjID={obj_id}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_obj_ids("prickad.pdf")
