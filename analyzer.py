import datetime

def parse_tff_date(date_str):
    """
    TFF formatındaki (dd.mm.yyyy) tarihi datetime.date nesnesine çevirir.
    Hatalı veya boş durumlarda None döner.
    """
    if not date_str:
        return None
    date_str = date_str.strip()
    try:
        return datetime.datetime.strptime(date_str, "%d.%m.%Y").date()
    except Exception:
        # TFF bazen sadece yıl yazabilir veya farklı formatta olabilir
        try:
            parts = date_str.split('.')
            if len(parts) == 3:
                return datetime.date(int(parts[2]), int(parts[1]), int(parts[0]))
        except Exception:
            pass
    return None

def detect_lig_level(lig_name):
    """
    Lig ismine göre lig seviyesini belirler:
    - 3: Profesyonel (Süper Lig, 1. Lig, 2. Lig, 3. Lig)
    - 2: Amatör Lisanslı (BAL, SAL, 1. Amatör)
    - 1: Amatör Lisanssız (2. Amatör ve altı)
    - 0: Bilinmiyor
    """
    if not lig_name:
        return 0
    
    lig_upper = lig_name.upper().replace('İ', 'I').replace('Ş', 'S').replace('Ç', 'C').replace('Ğ', 'G').replace('Ü', 'U').replace('Ö', 'O')
    
    # Profesyonel Ligler
    prof_keywords = ["SUPER LIG", "1. LIG", "2. LIG", "3. LIG", "TFF 1", "TFF 2", "TFF 3", "PROFESYONEL LIG"]
    if any(k in lig_upper for k in prof_keywords) and "2. AMATOR" not in lig_upper and "1. AMATOR" not in lig_upper:
        return 3
        
    # BAL, SAL, 1. Amatör (Lisanslı)
    lisansli_keywords = ["BOLGESEL AMATOR", "BAL", "SUPER AMATOR", "SAL", "1. AMATOR", "1.AMATOR"]
    if any(k in lig_upper for k in lisansli_keywords) and "2. AMATOR" not in lig_upper:
        return 2
        
    # 2. Amatör (Lisanssız)
    lisanssiz_keywords = ["2. AMATOR", "2.AMATOR", "İKİNCİ AMATÖR"]
    if any(k in lig_upper for k in lisanssiz_keywords):
        return 1
        
    return 0

def analyze_license_status(license_history):
    """
    Oyuncunun lisans geçmişini analiz eder.
    license_history: [{'club_name': str, 'issue_date': str, 'license_type': str, 'lig_level_detected': int}]
    
    Geri dönüş değeri:
    {
        'status': 'Profesyonel' | 'Lisanslı' | 'İstisna' | 'Lisanssız',
        'last_club': str,
        'last_lig': str,
        'reason': str
    }
    """
    CRITICAL_DATE = datetime.date(2025, 8, 1)
    
    if not license_history:
        return {
            'status': 'Lisanssız',
            'last_club': '-',
            'last_lig': '-',
            'reason': 'TFF Bilgi Bankasında lisans kaydı bulunamadı.'
        }
        
    # Lisansları veriliş tarihine göre sıralayalım (eskiden yeniye)
    parsed_licenses = []
    for lic in license_history:
        p_date = parse_tff_date(lic.get('issue_date'))
        if p_date:
            parsed_licenses.append({
                'club_name': lic.get('club_name', '-'),
                'issue_date_obj': p_date,
                'issue_date_str': lic.get('issue_date', '-'),
                'license_type': lic.get('license_type', ''),
                'lig_level': lic.get('lig_level_detected', 0)
            })
            
    # Eğer tarih parse edilebilen hiç lisans yoksa son lisans kaydını varsayılan tarih olmadan alalım
    if not parsed_licenses:
        return {
            'status': 'Lisanssız',
            'last_club': license_history[-1].get('club_name', '-'),
            'last_lig': '-',
            'reason': 'Lisans kayıtlarının tarihleri doğrulanamadı (2025 8. ay öncesi kabul edildi).'
        }
        
    # Tarihe göre sırala
    parsed_licenses.sort(key=lambda x: x['issue_date_obj'])
    
    # En son lisans kaydı
    last_lic = parsed_licenses[-1]
    
    # Kural 1: Kritik tarihten (2025 8. ay) sonra lisans kaydı yoksa doğrudan Lisanssız
    recent_licenses = [l for l in parsed_licenses if l['issue_date_obj'] >= CRITICAL_DATE]
    if not recent_licenses:
        return {
            'status': 'Lisanssız',
            'last_club': last_lic['club_name'],
            'last_lig': '-',
            'reason': f"Ağustos 2025 sonrasında lisans kaydı bulunmamaktadır. Son lisans tarihi: {last_lic['issue_date_str']}"
        }
        
    # Ağustos 2025 sonrası lisansı var. Şimdi lig düzeylerini ve tescil türlerini analiz edelim.
    
    # Kural 2: 3. lig ve üzeri liglerde yer alan sporcular profesyonel olarak geçer. 
    # Mevcut durumuna bakılmaksızın bu tarihten bugüne kadar herhangi bir tarihte bu liglerde lisansı varsa profesyonel yaz.
    has_prof_history = False
    for l in recent_licenses:
        l_type = l['license_type'].upper()
        if "PROFESYONEL" in l_type or l['lig_level'] == 3:
            has_prof_history = True
            break
            
    if has_prof_history:
        return {
            'status': 'Profesyonel',
            'last_club': last_lic['club_name'],
            'last_lig': '3. Lig veya Üzeri (Profesyonel)',
            'reason': 'Ağustos 2025 ve sonrasında profesyonel lig lisans kaydı bulunmaktadır.'
        }
        
    # Kural 3 (İstisna): 2025 8.ayından sonra lisanslı kategorisinde (BAL, SAL, 1. Amatör) olup da 
    # daha sonrasında 2. amatöre transfer olan futbolcular istisna statüsüne girer.
    # Yani kronolojik sırada issue_date_obj sırasına göre:
    # Önce 'Lisanslı' düzeyinde (lig_level == 2) bir lisans olacak, 
    # sonraki tarihlerden birinde 'Lisanssız' düzeyine (lig_level == 1) geçiş olacak.
    has_lisansli_before = False
    is_istisna = False
    
    for l in recent_licenses:
        # Eğer bu kayıtta lisanslı düzeyindeyse işaretle
        if l['lig_level'] == 2:
            has_lisansli_before = True
        # Eğer lisanslı kaydından sonraki bir tarihte 2. amatöre (lig_level == 1) geçtiyse İstisnadır
        elif l['lig_level'] == 1 and has_lisansli_before:
            is_istisna = True
            
    if is_istisna:
        return {
            'status': 'İstisna',
            'last_club': last_lic['club_name'],
            'last_lig': '2. Amatör (Süper/1. Amatör Geçmişli)',
            'reason': 'Ağustos 2025 sonrası Lisanslı kategorisinde (BAL/SAL/1. Amatör) oynadıktan sonra 2. Amatör lige transfer olmuştur.'
        }
        
    # Kural 4: Bölgesel amatör lig süper amatör lig ya da 1. amatör ligde yer alıyorsa lisanslıdır.
    # (Son lisansının durumuna bakarız çünkü İstisna veya Profesyonel geçmişi yok)
    if last_lic['lig_level'] == 2:
        return {
            'status': 'Lisanslı',
            'last_club': last_lic['club_name'],
            'last_lig': 'BAL, SAL veya 1. Amatör',
            'reason': 'Ağustos 2025 sonrasında güncel amatör lisansı (BAL/SAL/1. Amatör) bulunmaktadır.'
        }
        
    # Kural 5: 2. amatör veya daha alt liglerde yer alıyorsa lisanssızdır.
    if last_lic['lig_level'] == 1:
        return {
            'status': 'Lisanssız',
            'last_club': last_lic['club_name'],
            'last_lig': '2. Amatör veya Altı',
            'reason': 'Ağustos 2025 sonrası sadece 2. Amatör veya daha alt liglerde lisans kaydı bulunmaktadır.'
        }
        
    # Varsayılan Amatör / Lisanssız durumları (Lig düzeyi tespit edilememişse)
    # Eğer lig düzeyi 0 (Bilinmiyor) ise ve lisans türü "Amatör" ise, varsayılan olarak Lisanssız kabul edelim veya
    # kullanıcıya bilgi verelim.
    return {
        'status': 'Lisanslı', # Muhtemelen amatör lisanslı
        'last_club': last_lic['club_name'],
        'last_lig': 'Amatör (Lig Seviyesi Belirlenemedi)',
        'reason': 'Ağustos 2025 sonrası amatör lisansı bulunmaktadır fakat lig seviyesi tespit edilememiştir.'
    }
