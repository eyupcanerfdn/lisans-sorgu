import streamlit as st
import pandas as pd
import time
import datetime
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
import io

from crawler import GoldenLigCrawler, TFFCrawler
from analyzer import analyze_license_status, detect_lig_level

# Sayfa Yapılandırması ve Premium Tema
st.set_page_config(
    page_title="Goldenlig - Oyuncu Lisans Analiz Sistemi",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS ile Görsel Arayüzü Güzelleştirme (Premium Hissiyat)
st.markdown("""
<style>
    /* Google Fonts yükle */
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&display=swap');
    
    /* Genel font ve arkaplan ayarları */
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
    }
    
    /* Başlık Alanı Tasarımı */
    .header-container {
        background: linear-gradient(135deg, #0f2027, #203a43, #2c5364);
        padding: 2.5rem;
        border-radius: 16px;
        box-shadow: 0 8px 32px 0 rgba(31, 38, 135, 0.37);
        backdrop-filter: blur(4px);
        border: 1px solid rgba(255, 255, 255, 0.18);
        margin-bottom: 2rem;
        text-align: center;
        color: white;
    }
    
    .header-title {
        font-size: 2.8rem;
        font-weight: 800;
        margin-bottom: 0.5rem;
        background: linear-gradient(to right, #00c6ff, #0072ff);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        letter-spacing: 1px;
    }
    
    .header-subtitle {
        font-size: 1.1rem;
        font-weight: 300;
        opacity: 0.9;
    }
    
    /* Statü Kartları */
    .status-card {
        padding: 1.2rem;
        border-radius: 12px;
        color: white;
        font-weight: 600;
        text-align: center;
        box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        transition: transform 0.2s ease;
    }
    
    .status-card:hover {
        transform: translateY(-5px);
    }
    
    .status-prof { background: linear-gradient(135deg, #FF416C, #FF4B2B); }
    .status-lic { background: linear-gradient(135deg, #11998e, #38ef7d); }
    .status-exc { background: linear-gradient(135deg, #f857a6, #ff5858); }
    .status-none { background: linear-gradient(135deg, #bdc3c7, #2c3e50); }
    
    /* Custom Buton Tasarımı */
    div.stButton > button {
        background: linear-gradient(to right, #00c6ff, #0072ff) !important;
        color: white !important;
        border-radius: 8px !important;
        border: none !important;
        padding: 0.6rem 2rem !important;
        font-weight: 600 !important;
        font-size: 1rem !important;
        box-shadow: 0 4px 15px rgba(0, 114, 255, 0.3) !important;
        transition: all 0.3s ease !important;
        width: 100%;
    }
    
    div.stButton > button:hover {
        transform: scale(1.02) !important;
        box-shadow: 0 6px 20px rgba(0, 114, 255, 0.5) !important;
    }
    
    /* Sidebar başlığı */
    .sidebar-title {
        font-size: 1.5rem;
        font-weight: 800;
        color: #0072ff;
        margin-bottom: 1.5rem;
    }
</style>
""", unsafe_allow_html=True)

# Başlık Bölümü
st.markdown("""
<div class="header-container">
    <div class="header-title">⚽ Goldenlig - Oyuncu Lisans Analiz Sistemi</div>
    <div class="header-subtitle">Eskişehir A Grubu takımlarındaki oyuncuların TFF lisans durumlarını otomatik olarak sorgular ve analiz eder.</div>
</div>
""", unsafe_allow_html=True)

# Sol Sidebar Panel
st.sidebar.markdown('<div class="sidebar-title">⚙️ Kontrol Paneli</div>', unsafe_allow_html=True)

st.sidebar.subheader("🔑 Goldenlig Yönetici Girişi")
gl_email = st.sidebar.text_input("Yönetici E-posta", value="eyupcanerfdn@gmail.com")
gl_password = st.sidebar.text_input("Şifre", value="12345678", type="password")

st.sidebar.subheader("🛡️ Tarayıcı Yapılandırması")
headless_mode = st.sidebar.checkbox("Arka Planda Çalıştır (Headless)", value=False, 
                                     help="İşlemleri tarayıcıyı göstermeden arka planda yapar. TFF'nin bot korumasına takılmamak için kapalı tutulması önerilir.")

st.sidebar.subheader("📊 Analiz Ayarları")
only_conflict_birthdate = st.sidebar.checkbox("Akıllı Doğum Tarihi Çekme", value=True,
                                               help="Sadece TFF'de aynı isimden birden fazla oyuncu çıktığı (çakışma olduğu) durumlarda Goldenlig'den doğum tarihini çekerek süreyi ciddi oranda kısaltır.")

# Statü Rehberi
st.sidebar.subheader("💡 Statü Kuralları")
st.sidebar.markdown("""
*   **Profesyonel:** Ağustos 2025'ten bugüne kadar herhangi bir tarihte 3. Lig ve üzeri liglerde lisansı olanlar.
*   **Lisanslı:** Güncel lisansı BAL, Süper Amatör veya 1. Amatör Lig'de olanlar.
*   **İstisna:** Ağustos 2025 sonrası Lisanslı liglerde oynayıp, daha sonra 2. Amatör'e transfer olanlar.
*   **Lisanssız:** Ağustos 2025 sonrası lisansı olmayanlar veya sadece 2. Amatör ve altı liglerde lisansı olanlar.
""")

# Statü Kartları Görsel Rehberi
col_p, col_l, col_e, col_n = st.columns(4)
with col_p:
    st.markdown('<div class="status-card status-prof">Profesyonel<br><span style="font-weight: 300; font-size: 0.8rem;">3. Lig ve Üzeri</span></div>', unsafe_allow_html=True)
with col_l:
    st.markdown('<div class="status-card status-lic">Lisanslı<br><span style="font-weight: 300; font-size: 0.8rem;">BAL, SAL, 1. Amatör</span></div>', unsafe_allow_html=True)
with col_e:
    st.markdown('<div class="status-card status-exc">İstisna<br><span style="font-weight: 300; font-size: 0.8rem;">Üst Ligden 2. Amatöre Geçen</span></div>', unsafe_allow_html=True)
with col_n:
    st.markdown('<div class="status-card status-none">Lisanssız<br><span style="font-weight: 300; font-size: 0.8rem;">2. Amatör veya Lisanssız</span></div>', unsafe_allow_html=True)

st.write("")
st.write("")

# Ana Buton
start_btn = st.button("🚀 Lisans Sorgulama ve Analiz İşlemini Başlat")

# Sonuçları saklayacak ve dinamik gösterecek alanlar
log_placeholder = st.empty()
progress_bar = st.empty()
status_text = st.empty()

if start_btn:
    # Selenium WebDriver Yapılandırması
    chrome_options = Options()
    if headless_mode:
        chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    chrome_options.add_argument("--ignore-certificate-errors")
    
    log_messages = []
    
    def log(msg):
        log_messages.append(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}")
        log_placeholder.code("\n".join(log_messages))
        
    log("Tarayıcı başlatılıyor...")
    
    try:
        import os
        # Streamlit Cloud (Linux) ortamı için Chromium ve ChromeDriver yollarını ayarlıyoruz
        if os.path.exists("/usr/bin/chromium"):
            chrome_options.binary_location = "/usr/bin/chromium"
            
        if os.path.exists("/usr/bin/chromium-driver"):
            service = Service(executable_path="/usr/bin/chromium-driver")
            driver = webdriver.Chrome(service=service, options=chrome_options)
        else:
            driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
        log("Tarayıcı başarıyla başlatıldı.")
        
        gl_crawler = GoldenLigCrawler(driver)
        tff_crawler = TFFCrawler(driver)
        
        # 1. Goldenlig Login
        log("Goldenlig admin paneline giriş yapılıyor...")
        gl_crawler.login(gl_email, gl_password)
        log("Goldenlig giriş işlemi başarılı.")
        
        # 2. Takımları Çek
        log("Tüm takımlar listeleniyor (filtre yok, tüm sayfalar taranacak)...")
        teams = gl_crawler.get_teams()
        log(f"Toplam {len(teams)} takım bulundu.")
        
        if not teams:
            log("Filtreye uygun takım bulunamadı. İşlem durduruldu.")
            driver.quit()
            st.stop()
            
        all_players_data = []
        total_teams = len(teams)
        
        # Her takım için oyuncuları çek ve analiz et
        for team_idx, team in enumerate(teams):
            team_name = team['team_name']
            members_url = team['members_url']
            
            log(f"\n({team_idx + 1}/{total_teams}) '{team_name}' takımı oyuncuları çekiliyor...")
            progress_bar.progress((team_idx) / total_teams)
            status_text.text(f"Mevcut Takım: {team_name} ({team_idx + 1}/{total_teams})")
            
            players = gl_crawler.get_team_members(members_url)
            log(f"  Takımda {len(players)} oyuncu listelendi.")
            
            for player in players:
                p_name = player['name']
                p_email = player['email']
                
                log(f"  - {p_name} sorgulanıyor...")
                
                birth_date = None
                # Eğer Seçenek B ise veya TFF'de çakışma durumuna bakmadan doğum tarihini en baştan çekmek istiyorsak
                if not only_conflict_birthdate:
                    birth_date = gl_crawler.get_user_birthdate(p_name, p_email)
                    # Tekrar takım sayfasına dönmemiz gerekir
                    driver.get(members_url)
                    time.sleep(2)
                    
                # 3. TFF Arama
                tff_crawler.search_player(p_name)
                
                # Eşleştirme yapalım
                match_result = tff_crawler.match_and_get_detail_url(p_name, birth_date)
                
                # Eğer çakışma olduysa ve doğum tarihini en başta çekmediysek, şimdi akıllıca çekelim
                if not match_result and only_conflict_birthdate:
                    log(f"    Çakışma veya eşleşme sorunu tespit edildi. Goldenlig profilinden doğum tarihi alınıyor...")
                    birth_date = gl_crawler.get_user_birthdate(p_name, p_email)
                    
                    # Doğum tarihi alındıktan sonra tekrar TFF araması yapalım
                    tff_crawler.search_player(p_name)
                    match_result = tff_crawler.match_and_get_detail_url(p_name, birth_date)
                    
                # Lisans geçmişi tablosunu alıp analiz edelim
                license_history = []
                if match_result and match_result.get('detail_url'):
                    license_history = tff_crawler.get_license_history(match_result['detail_url'])
                    
                    # Eğer Ağustos 2025 sonrası lisansı varsa kulübün ligine bakalım
                    CRITICAL_DATE = datetime.date(2025, 8, 1)
                    has_recent_license = False
                    
                    for lic in license_history:
                        issue_date_obj = datetime.datetime.strptime(lic['issue_date'], "%d.%m.%Y").date() if lic.get('issue_date') else None
                        if issue_date_obj and issue_date_obj >= CRITICAL_DATE:
                            has_recent_license = True
                            
                    if has_recent_license:
                        # Son lisans kaydındaki kulübün ligini tespit et
                        for lic in license_history:
                            issue_date_obj = datetime.datetime.strptime(lic['issue_date'], "%d.%m.%Y").date() if lic.get('issue_date') else None
                            if issue_date_obj and issue_date_obj >= CRITICAL_DATE:
                                # Kulüp ligini Google/DDG üzerinden ara
                                club_name = lic['club_name']
                                # Eğer lisans türü Profesyonel ise doğrudan profesyonel seviye ver
                                if "PROFESYONEL" in lic['license_type'].upper():
                                    lic['lig_level_detected'] = 3
                                else:
                                    # Google araması ile lig tespit et
                                    detected_lig = tff_crawler.get_club_league_via_search(club_name)
                                    lic['lig_level_detected'] = detect_lig_level(detected_lig)
                                    lic['detected_lig_name'] = detected_lig
                                    
                # Lisans durumunu analiz et
                analysis = analyze_license_status(license_history)
                
                # Sütun verilerini ekle:
                # 1. Ad, 2. Soyad, 3. TFF'de Kayıtlı Olduğu Takım, 4. Takımın Bulunduğu Lig, 5. Lisans Durumu
                p_parts = p_name.split()
                p_soyad = p_parts[-1] if len(p_parts) >= 2 else ""
                p_ad = " ".join(p_parts[:-1]) if len(p_parts) >= 2 else p_name
                
                # TFF kayıtlı olduğu takım
                tff_registered_club = analysis['last_club']
                # Takımın ligi
                detected_league_info = analysis['last_lig']
                # Lisans durumu
                license_status = analysis['status']
                
                all_players_data.append({
                    "Ad": p_ad,
                    "Soyad": p_soyad,
                    "TFF Kayıtlı Olduğu Takım": tff_registered_club,
                    "Bulunduğu Lig": detected_league_info,
                    "Lisans Durumu": license_status,
                    "Goldenlig Takımı": team_name,
                    "Açıklama": analysis['reason']
                })
                
                log(f"    Sonuç: {p_name} -> Statü: {license_status} ({analysis['reason']})")
                
        progress_bar.progress(1.0)
        status_text.text("Tüm takımların sorgulama ve analiz işlemleri tamamlandı!")
        log("Sorgulama başarıyla tamamlandı. Tarayıcı kapatılıyor...")
        driver.quit()
        
        # Sonuçları DataFrame'e dönüştür
        df = pd.DataFrame(all_players_data)
        
        # Streamlit'te listeleme
        st.subheader("📊 Sorgulama Sonuç Tablosu")
        # 5 ana sütunu göster
        display_df = df[["Ad", "Soyad", "TFF Kayıtlı Olduğu Takım", "Bulunduğu Lig", "Lisans Durumu", "Goldenlig Takımı", "Açıklama"]]
        st.dataframe(display_df, use_container_width=True)
        
        # Excel İndirme Butonu (openpyxl & pandas)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            display_df.to_excel(writer, index=False, sheet_name='Lisans Durumları')
        processed_data = output.getvalue()
        
        st.write("")
        st.download_button(
            label="📥 Sonuçları Excel Olarak İndir (.xlsx)",
            data=processed_data,
            file_name="oyuncular_lisans_durumu_raporu.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        
    except Exception as e:
        log(f"Hata Oluştu: {e}")
        try:
            driver.quit()
        except Exception:
            pass
        st.error(f"İşlem sırasında bir hata oluştu: {e}")
