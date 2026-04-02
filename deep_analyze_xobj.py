
import os
from pypdf import PdfReader
import hashlib

def get_xobj_fingerprint(xobj_dict):
    fingerprints = []
    for name in xobj_dict:
        obj = xobj_dict[name].get_object()
        subtype = obj.get("/Subtype")
        try:
            data = obj.get_data()
            h = hashlib.md5(data).hexdigest()
            fingerprints.append(f"{name}:{subtype}_{h[:8]}")
            
            # If it's a form, check its internal resources too
            if subtype == "/Form":
                res = obj.get("/Resources")
                if res:
                    sub_xobj = res.get("/XObject")
                    if sub_xobj:
                        subs = get_xobj_fingerprint(sub_xobj)
                        fingerprints.extend([f"{name}->{s}" for s in subs])
        except:
            fingerprints.append(f"{name}:{subtype}_err")
    return fingerprints

def analyze_stamps_deep_xobj(path):
    print(f"\n--- Deep XObject Analysis: {os.path.basename(path)} ---")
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
                                res = n_obj.get("/Resources")
                                if res:
                                    xobj = res.get("/XObject")
                                    if xobj:
                                        fp = get_xobj_fingerprint(xobj)
                                        print(f"Page {i+1} Stamp {j+1}: Contents='{contents}', XObjs={fp}")
                                    else:
                                        # Maybe the N object itself has data (if it's a stream)
                                        try:
                                            data = n_obj.get_data()
                                            h = hashlib.md5(data).hexdigest()
                                            print(f"Page {i+1} Stamp {j+1}: Contents='{contents}', N_Hash={h[:8]}")
                                        except:
                                            pass
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    analyze_stamps_deep_xobj("stamps.pdf")
    analyze_stamps_deep_xobj("prickad.pdf")
