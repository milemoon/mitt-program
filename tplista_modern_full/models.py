# tplista_modern_full/models.py
from typing import Optional

class OrderModel:
    def __init__(self):
        self.rows={}
    def add_or_increment(self, art):
        artnr=art['Artikelnummer']
        if artnr in self.rows:
            self.rows[artnr]['Antal']=float(self.rows[artnr]['Antal'])+1.0
        else:
            self.rows[artnr]={
                'RadID':artnr,
                'Artikelnummer':artnr,
                'Artikelnummer_Orig': art.get('Artikelnummer_Orig', ''),
                'Benämning':art['Benämning'],
                'Listpris':float(art.get('Listpris',0.0)),
                'Avtalspris':float(art.get('Avtalspris',0.0)),
                'Kostpris':float(art.get('Kostpris',0.0)),
                'Staffling 4st': float(art.get('Staffling 4st', 0.0) or 0.0),
                'Staffling 10st': float(art.get('Staffling 10st', 0.0) or 0.0),
                'Antal':1.0,
                'IsBillableRow':False,
                'IsFreeHoursRow':False,
            }
    def add_billable_row(self, rad_id, name, unit, listpris, avtalspris, kostpris, qty_or_sum, setup_price, markup_percent, avtalskund):
        if unit in ('h','st'):
            sell_unit=avtalspris if (avtalskund and avtalspris>0.0) else listpris
            row={
                'RadID':rad_id,
                'Artikelnummer':'',
                'Benämning':name,
                'Listpris':float(listpris),
                'Avtalspris':float(avtalspris),
                'Kostpris':float(kostpris),
                'Antal':float(qty_or_sum),
                'Unit':unit,
                'IsBillableRow':True,
                'IsFreeHoursRow':False,
                'SetupPrice':float(setup_price) if setup_price else 0.0,
                'MarkupPercent':0.0,
                'BaseAmount':0.0,
                'SellUnitCache':float(sell_unit),
            }
        else:
            base=float(qty_or_sum)
            markup_percent=0.0 if markup_percent is None else float(markup_percent)
            if 0<markup_percent<1:
                markup_percent*=100.0
            sell_amount= base*(1.0+markup_percent/100.0) if markup_percent else base
            row={
                'RadID':rad_id,
                'Artikelnummer':'',
                'Benämning':name,
                'Listpris':0.0,
                'Avtalspris':0.0,
                'Kostpris':0.0,
                'Antal':1.0,
                'Unit':unit,
                'IsBillableRow':True,
                'IsFreeHoursRow':False,
                'SetupPrice':0.0,
                'MarkupPercent':float(markup_percent),
                'BaseAmount':base,
                'SellUnitCache':float(sell_amount),
            }
        self.rows[rad_id]=row
    def add_free_hours_row(self, rad_id, name, hour_cost, qty_hours):
        self.rows[rad_id]={
            'RadID':rad_id,
            'Artikelnummer':'',
            'Benämning':name,
            'Listpris':0.0,
            'Avtalspris':0.0,
            'Kostpris':float(hour_cost),
            'Antal':float(qty_hours),
            'Unit':'h',
            'IsBillableRow':True,
            'IsFreeHoursRow':True,
            'SetupPrice':0.0,
            'MarkupPercent':0.0,
            'BaseAmount':0.0,
            'SellUnitCache':0.0,
        }
    def find_free_hours_row_id(self) -> Optional[str]:
        for rid, r in self.rows.items():
            if r.get('IsFreeHoursRow', False):
                return rid
        return None
    def increment(self, row_id, step: float = 1.0):
        if row_id in self.rows:
            new_qty=max(0.0, float(self.rows[row_id]['Antal'])+float(step))
            if new_qty==0.0:
                self.delete(row_id)
            else:
                self.rows[row_id]['Antal']=new_qty
    def set_quantity(self, row_id, qty: float):
        if row_id in self.rows:
            if qty<=0:
                self.delete(row_id)
            else:
                self.rows[row_id]['Antal']=float(qty)
    def delete(self, row_id):
        if row_id in self.rows:
            del self.rows[row_id]
