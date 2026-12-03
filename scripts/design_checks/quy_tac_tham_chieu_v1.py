"""Quy tac tham chieu v1.0, dung de doi chieu khi lap trinh; khong phai Flask service da tich hop."""
from calendar import monthrange
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


class RuleError(ValueError):
    pass


def ngay(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise RuleError('Ngay phai theo YYYY-MM-DD')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise RuleError('Ngay khong ton tai') from exc


def so(value, label='Gia tri'):
    if isinstance(value, bool) or value is None:
        raise RuleError(label+' khong hop le')
    try:
        parsed=Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise RuleError(label+' phai la so') from exc
    if not parsed.is_finite() or parsed < 0 or parsed > Decimal('999999999999'):
        raise RuleError(label+' vuot gioi han')
    return parsed


def tien(value, positive=False):
    parsed=so(value, 'So tien')
    if parsed != parsed.to_integral_value() or (positive and parsed <= 0):
        raise RuleError('Tien phai nguyen dong va dung dau')
    return int(parsed)


def lam_tron(value):
    return int(so(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def ky_thang(value):
    if not isinstance(value,str) or not re.fullmatch(r'(0[1-9]|1[0-2])/\d{4}',value):
        raise RuleError('Ky phai theo MM/YYYY')
    month,year=map(int,value.split('/'))
    if year < 1:raise RuleError('Nam khong hop le')
    return date(year,month,1),date(year,month,monthrange(year,month)[1])


def kiem_tra_hop_dong(start,end,rent,deposit,payday):
    a,b=ngay(start),ngay(end)
    if b <= a:raise RuleError('Ngay ket thuc phai sau ngay bat dau')
    rent=tien(rent,True);deposit=tien(deposit)
    payday=tien(payday,True)
    if payday > 31:raise RuleError('Han thanh toan phai tu 1 den 31')
    return dict(ngay_bat_dau=a.isoformat(),ngay_ket_thuc=b.isoformat(),gia_thue=rent,tien_coc=deposit,han_thanh_toan=payday)


def kich_hoat(start,end,today,apartment_status,active_count):
    a,b,current=ngay(start),ngay(end),ngay(today)
    if b <= a or not a <= current <= b:raise RuleError('Chi kich hoat trong thoi han thue')
    if apartment_status!='Trong' or active_count!=0:raise RuleError('Can ho khong kha dung')
    return 'HieuLuc','DangThue'


def gia_han(status,old_end,new_end,today):
    old,new,current=ngay(old_end),ngay(new_end),ngay(today)
    if status!='HieuLuc' or current > old or new <= old:raise RuleError('Khong du dieu kien gia han')
    return new.isoformat()


def ket_thuc(status,start,planned_end,actual_end,today,need_repair=False):
    a,b,actual,current=ngay(start),ngay(planned_end),ngay(actual_end),ngay(today)
    if status!='HieuLuc' or not a <= actual <= b or actual > current:raise RuleError('Ngay ket thuc thuc te khong hop le')
    return 'DaKetThuc','DangSuaChua' if need_repair else 'Trong'


def lap_hoa_don(*,ky,start,end,rent,fee,electric_old,electric_new,water_old,water_new,electric_price,water_price,payday=5,closed_end=None,contracts_in_month=1):
    first,last=ky_thang(ky);a,b=ngay(start),ngay(end)
    if b <= a:raise RuleError('Thoi han hop dong khong hop le')
    if closed_end is not None:
        actual=ngay(closed_end)
        if not a <= actual <= b:raise RuleError('Ngay ket thuc thuc te khong hop le')
        b=actual
    if contracts_in_month != 1:
        raise RuleError('Ky co chuyen khach: khong tu dong lap hoa don; can quy trinh tach ky ngoai phien ban 1.0')
    begin,finish=max(a,first),min(b,last)
    if begin > finish:raise RuleError('Hop dong khong co ngay thue trong ky')
    days=(finish-begin).days+1;denom=last.day
    rent=tien(rent,True);fee=tien(fee)
    ep,wp=tien(electric_price),tien(water_price)
    eo,en,wo,wn=[so(v,'Chi so') for v in (electric_old,electric_new,water_old,water_new)]
    if en < eo or wn < wo:raise RuleError('Chi so giam: doi chieu cong to, khong tu dong tinh')
    electric,water=en-eo,wn-wo
    amounts={'TienThue':lam_tron(Decimal(rent)*days/denom),'Dien':lam_tron(electric*ep),'Nuoc':lam_tron(water*wp),'DichVuKhac':lam_tron(Decimal(fee)*days/denom)}
    total=sum(amounts.values())
    if total <= 0 or total > 999999999999:raise RuleError('Tong tien ngoai gioi han')
    pay=tien(payday,True)
    if pay > 31:raise RuleError('Han thanh toan khong hop le')
    # Chot ngay cuoi thang; lap tu ngay 1 thang tiep theo.
    next_year,next_month=(last.year+1,1) if last.month==12 else (last.year,last.month+1)
    if next_year>9999:raise RuleError('Ky vuot pham vi ngay')
    due=date(next_year,next_month,min(pay,monthrange(next_year,next_month)[1]))
    return {'ky':ky,'tu_ngay':begin.isoformat(),'den_ngay':finish.isoformat(),'so_ngay_thue':days,'so_ngay_thang':denom,'dien_tieu_thu':str(electric),'nuoc_tieu_thu':str(water),'cac_khoan':amounts,'tong_tien':total,'ngay_lap_som_nhat':date(next_year,next_month,1).isoformat(),'han_thanh_toan':due.isoformat()}


def thanh_toan(total,received,payment):
    p,t,x=tien(total,True),tien(received),tien(payment,True)
    if t>p or x>p-t:raise RuleError('Khoan thu vuot so con phai tra')
    t+=x
    return {'phai_thu':p,'thuc_thu':t,'cong_no':p-t,'trang_thai':'DaThanhToan' if p==t else 'MotPhan'}


def bao_cao(invoices):
    p=t=0
    for item in invoices:
        a,b=tien(item['tong_tien'],True),tien(item['da_thu'])
        if b>a:raise RuleError('Du lieu cong no am')
        p+=a;t+=b
    return {'phai_thu':p,'thuc_thu':t,'cong_no':p-t}
