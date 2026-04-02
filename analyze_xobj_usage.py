
import os
from pypdf import PdfReader

def analyze_xobj_usage(path):
    print(f"\n--- XObject Usage Analysis: {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        xobj_usage = {} # xobj_name -> list of stamp indices
        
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
                                            if name not in xobj_usage: xobj_usage[name] = []
                                            xobj_usage[name].append(f"P{i+1}S{j+1}")
        
        for name, stamps in xobj_usage.items():
            print(f"XObject {name} is used by {len(stamps)} stamps: {stamps[:5]}...")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_xobj_usage("prickad.pdf")
