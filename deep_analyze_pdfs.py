
import os
from pypdf import PdfReader
import hashlib

def get_ap_info(annot):
    ap = annot.get("/AP")
    if not ap:
        return "No AP"
    
    n = ap.get("/N") # Normal appearance
    if not n:
        return "No /N in AP"
    
    n_obj = n.get_object()
    
    # Try to get a unique fingerprint of the appearance stream
    try:
        data = n_obj.get_data()
        fingerprint = hashlib.md5(data).hexdigest()
        
        # Also check for internal names in Resources
        res = n_obj.get("/Resources", {})
        xobj = res.get("/XObject", {})
        xobj_names = list(xobj.keys()) if xobj else []
        
        return f"Hash={fingerprint[:8]}, DataLen={len(data)}, XObjs={xobj_names}"
    except:
        return "Could not read stream data"

def analyze_stamps_deep(path):
    print(f"\n--- Deep Analysis: {os.path.basename(path)} ---")
    try:
        reader = PdfReader(path)
        for i, page in enumerate(reader.pages):
            if "/Annots" in page:
                annots = page["/Annots"]
                for j, a in enumerate(annots):
                    annot = a.get_object()
                    subtype = annot.get("/Subtype")
                    if subtype == "/Stamp":
                        contents = annot.get("/Contents", "N/A")
                        rect = annot.get("/Rect")
                        ap_info = get_ap_info(annot)
                        print(f"Page {i+1} Stamp {j+1}: Contents='{contents}', Rect={rect}, AP={ap_info}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_stamps_deep("stamps.pdf")
    analyze_stamps_deep("prickad.pdf")
