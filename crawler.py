import time
import re
import urllib.parse
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

class GoldenLigCrawler:
    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, 10)

    def login(self, email, password):
        """Goldenlig admin paneline giriş yapar."""
        print("Goldenlig giriş sayfasına gidiliyor...")
        self.driver.get("https://goldenlig.com/admin/login")
        time.sleep(2)
        
        email_input = self.wait.until(EC.presence_of_element_located((By.ID, "data.email")))
        password_input = self.driver.find_element(By.ID, "data.password")
        
        email_input.clear()
        email_input.send_keys(email)
        password_input.clear()
        password_input.send_keys(password)
        
        print("Giriş formu submit ediliyor...")
        password_input.submit()
        time.sleep(4)
        
        if "login" in self.driver.current_url:
            raise Exception("Goldenlig giriş başarısız! E-posta veya şifreyi kontrol edin.")
        print("Goldenlig girişi başarılı. Yönlendirilen URL:", self.driver.current_url)

    def get_teams(self):
        """
        Goldenlig admin panelindeki TÜM takımları listeler (filtre yok).
        Sayfalama (pagination) desteklidir - tüm sayfaları dolaşır.
        Dönen liste: [{'team_name': str, 'lig_name': str, 'members_url': str, 'member_count': int}]
        """
        print("Takımlar listesi sayfasına gidiliyor...")
        self.driver.get("https://goldenlig.com/admin/teams")
        time.sleep(3)
        
        # Filament'te sayfa başına kayıt sayısını artırmaya çalış (tüm takımları tek sayfada görmek için)
        try:
            # Per-page dropdown'ını bul ve en yüksek değeri seç
            per_page_selects = self.driver.find_elements(By.CSS_SELECTOR, "select[wire\\:model\\.live='tableRecordsPerPage'], select[wire\\:model='tableRecordsPerPage']")
            if per_page_selects:
                from selenium.webdriver.support.ui import Select
                select = Select(per_page_selects[0])
                options = select.options
                # En yüksek sayısal değeri bul (Tümü=all veya 50, 100 gibi)
                best_option = None
                best_value = 0
                for opt in options:
                    val = opt.get_attribute("value")
                    if val.lower() in ('all', '-1'):
                        best_option = opt
                        best_value = 99999
                        break
                    try:
                        num_val = int(val)
                        if num_val > best_value:
                            best_value = num_val
                            best_option = opt
                    except ValueError:
                        pass
                if best_option and best_value > 10:
                    select.select_by_value(best_option.get_attribute("value"))
                    print(f"Sayfa başına kayıt sayısı '{best_option.text}' olarak değiştirildi.")
                    time.sleep(3)
        except Exception as e:
            print(f"Per-page ayarı değiştirilemedi (normal, sayfalama ile devam edilecek): {e}")
        
        target_teams = []
        page_num = 1
        seen_team_names = set()  # Aynı takımı tekrar eklememek için
        max_pages = 10  # Sonsuz döngü koruması
        
        while page_num <= max_pages:
            print(f"Takımlar sayfası {page_num} taranıyor...")
            rows = self.driver.find_elements(By.CSS_SELECTOR, "tr.fi-ta-row")
            print(f"Bu sayfada {len(rows)} takım satırı bulundu.")
            
            new_teams_this_page = 0
            
            for row in rows:
                try:
                    cells = row.find_elements(By.CSS_SELECTOR, "td.fi-ta-cell")
                    if len(cells) < 4:
                        continue
                    
                    team_name = cells[1].text.strip()
                    lig_name = cells[2].text.strip()
                    
                    # Üye sayısını parse et (hücre indexi değişebilir, tüm hücreleri dene)
                    member_count = 0
                    for cell_idx in [4, 3, 5]:
                        if cell_idx < len(cells):
                            try:
                                member_count = int(cells[cell_idx].text.strip())
                                break
                            except ValueError:
                                continue
                    
                    # Tekrar kontrolü
                    if team_name in seen_team_names:
                        continue
                    seen_team_names.add(team_name)
                        
                    # FİLTRE YOK - TÜM TAKIMLARI AL
                    # Satırdaki members linkini bul
                    links = row.find_elements(By.TAG_NAME, "a")
                    members_url = None
                    for link in links:
                        href = link.get_attribute("href")
                        if href and href.endswith("/members"):
                            members_url = href
                            break
                    
                    # Eğer members linki bulunamazsa edit linkinden türet
                    if not members_url and links:
                        for link in links:
                            href = link.get_attribute("href")
                            if href and "/edit" in href:
                                members_url = href.replace("/edit", "/members")
                                break
                    
                    # Hala bulunamadıysa takım ID'sinden URL oluştur
                    if not members_url and links:
                        for link in links:
                            href = link.get_attribute("href")
                            if href and "/teams/" in href:
                                # https://goldenlig.com/admin/teams/XX -> https://goldenlig.com/admin/teams/XX/members
                                base_url = href.rstrip('/')
                                if not base_url.endswith("/edit") and not base_url.endswith("/members"):
                                    members_url = base_url + "/members"
                                break
                                
                    if members_url:
                        target_teams.append({
                            'team_name': team_name,
                            'lig_name': lig_name,
                            'members_url': members_url,
                            'member_count': member_count
                        })
                        new_teams_this_page += 1
                        print(f"  [{len(target_teams)}] Bulunan Takım: {team_name} (Lig: {lig_name})")
                    else:
                        print(f"  UYARI: {team_name} için members URL bulunamadı, atlanıyor.")
                except Exception as e:
                    print(f"Satır ayrıştırma hatası: {e}")
            
            print(f"Bu sayfadan {new_teams_this_page} yeni takım eklendi. Toplam: {len(target_teams)}")
            
            # Sonraki sayfa butonunu kontrol et (Filament pagination)
            try:
                next_buttons = self.driver.find_elements(By.CSS_SELECTOR, 
                    "button[aria-label*='Sonraki'], button[aria-label*='Next'], "
                    "button[wire\\:click*='nextPage'], button[rel='next']")
                
                # Tıklanabilir durumda mı kontrol et
                next_button = None
                for btn in next_buttons:
                    if btn.is_enabled() and btn.is_displayed():
                        # Disabled attribute kontrolü
                        disabled = btn.get_attribute("disabled")
                        if not disabled:
                            next_button = btn
                            break
                
                if next_button:
                    print("Sonraki sayfaya geçiliyor...")
                    self.driver.execute_script("arguments[0].click();", next_button)
                    time.sleep(3)
                    page_num += 1
                else:
                    print("Sonraki sayfa butonu bulunamadı veya pasif. Tarama bitti.")
                    break
            except Exception as e:
                print(f"Sayfa geçiş kontrol hatası: {e}")
                break
        
        print(f"\n=== TOPLAM {len(target_teams)} TAKIM BULUNDU ===")
        return target_teams

    def get_team_members(self, members_url):
        """Takım üyelerinin listesini döner: [{'name': str, 'email': str}]"""
        print(f"Takım üyeleri sayfasına gidiliyor: {members_url}")
        self.driver.get(members_url)
        time.sleep(3)
        
        members = []
        rows = self.driver.find_elements(By.CSS_SELECTOR, "tr.fi-ta-row")
        print(f"Takımda {len(rows)} üye satırı bulundu.")
        
        for row in rows:
            try:
                cells = row.find_elements(By.CSS_SELECTOR, "td.fi-ta-cell")
                if len(cells) < 3:
                    continue
                
                # Hücre 2'de Ad Soyad ve altında email bulunur (Bedirhan Akçay\nbedirhanakcay77@outlook.com)
                name_email_text = cells[2].text.strip()
                if not name_email_text:
                    continue
                
                parts = name_email_text.split('\n')
                name = parts[0].strip()
                email = parts[1].strip() if len(parts) > 1 else ""
                
                members.append({
                    'name': name,
                    'email': email
                })
            except Exception as e:
                print("Üye hücresi ayrıştırma hatası:", e)
                
        return members

    def get_user_birthdate(self, name, email):
        """
        Goldenlig kullanıcılar sayfasında e-posta ile arama yapıp kullanıcının doğum tarihini çeker.
        Dönen değer: YYYY-MM-DD formatında date string veya None
        """
        if not email:
            return None
            
        print(f"Kullanıcı doğum tarihi aranıyor: {name} ({email})...")
        self.driver.get("https://goldenlig.com/admin/users")
        time.sleep(3)
        
        try:
            # Arama inputunu bul: tableFilters.search.q
            search_input = self.wait.until(EC.presence_of_element_located((By.ID, "tableFilters.search.q")))
            search_input.clear()
            search_input.send_keys(email)
            search_input.send_keys(Keys.ENTER)
            time.sleep(3)
            
            # Çıkan satırlardan edit linkini al
            rows = self.driver.find_elements(By.CSS_SELECTOR, "tr.fi-ta-row")
            if not rows:
                print(f"  Kullanıcı bulunamadı: {email}")
                return None
                
            # İlk satırdaki edit linkine git
            links = rows[0].find_elements(By.TAG_NAME, "a")
            edit_url = None
            for link in links:
                href = link.get_attribute("href")
                if href and href.endswith("/edit"):
                    edit_url = href
                    break
                    
            if edit_url:
                print(f"  Kullanıcı edit sayfasına gidiliyor: {edit_url}")
                self.driver.get(edit_url)
                time.sleep(3)
                
                # data.birth_date inputunu bulup value değerini al
                birth_date_input = self.driver.find_element(By.ID, "data.birth_date")
                birth_date = birth_date_input.get_attribute("value")
                print(f"  Doğum tarihi bulundu: {birth_date}")
                return birth_date
        except Exception as e:
            print(f"  Kullanıcı doğum tarihi çekme hatası: {e}")
            
        return None


class TFFCrawler:
    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, 10)

    def search_player(self, name):
        """TFF Bilgi Bankasında oyuncu ismi ile arama yapar. Statü: Tümü olarak arar."""
        print(f"TFF'de oyuncu sorgulanıyor: {name}...")
        self.driver.get("https://www.tff.org/Default.aspx?pageID=130")
        time.sleep(3)
        
        # Reklamları ve Pop-up overlay'leri temizle (Tıklama engellerini kaldırır)
        self.driver.execute_script("""
            var ads = document.querySelectorAll('img[src*="Reklam"], div[id*="reklam"], iframe');
            for (var i = 0; i < ads.length; i++) {
                ads[i].parentNode.removeChild(ads[i]);
            }
            var popups = document.querySelectorAll('.adpopup-overlay, .adpopup, div[class*="adpopup"], div[id*="adpopup"]');
            for (var i = 0; i < popups.length; i++) {
                popups[i].parentNode.removeChild(popups[i]);
            }
        """)
        
        # İsim ve Soyisim ayrıştırma (Basit kelime bazlı split)
        parts = name.strip().split()
        if len(parts) < 2:
            ad = name
            soyad = ""
        else:
            soyad = parts[-1]
            ad = " ".join(parts[:-1])
            
        ad_input = self.wait.until(EC.presence_of_element_located((By.ID, "ctl00_MPane_m_130_696_ctnr_m_130_696_txtAd")))
        soyad_input = self.driver.find_element(By.ID, "ctl00_MPane_m_130_696_ctnr_m_130_696_txtSoyad")
        
        ad_input.clear()
        ad_input.send_keys(ad)
        soyad_input.clear()
        soyad_input.send_keys(soyad)
        
        # ===== STATÜYÜ "TÜMÜ" OLARAK SEÇ (DOM Tabanlı Tıklama Yöntemi) =====
        # TFF sayfasında Telerik AJAX kütüphanesi client-side ($find) tanımlı olmadığı için,
        # doğrudan DOM elementlerini tetikleyerek seçim yapıyoruz.
        combo_id = "ctl00_MPane_m_130_696_ctnr_m_130_696_cmbStatu"
        
        try:
            # 1. Dropdown menüyü aç (Arrow yerine Image elementi bulunuyor)
            try:
                combo_image = self.driver.find_element(By.ID, f"{combo_id}_Image")
                self.driver.execute_script("arguments[0].click();", combo_image)
                time.sleep(1.5)
            except Exception as e:
                print(f"  Dropdown açma imajı bulunamadı: {e}")
            
            # 2. 'Tümü' seçeneğine (c0 elementine) tıkla
            c0 = self.driver.find_element(By.ID, f"{combo_id}_c0")
            if c0.is_displayed():
                c0.click()
            else:
                self.driver.execute_script("arguments[0].click();", c0)
            print("  Statü seçimi: 'Tümü' (c0) seçildi.")
            time.sleep(1)
            
        except Exception as e:
            print(f"  Statü 'Tümü' seçilirken hata oluştu: {e}")
            # Fallback olarak gizli inputları zorla güncelle
            try:
                self.driver.execute_script(f"""
                    var valEl = document.getElementById('{combo_id}_value');
                    var inputEl = document.getElementById('{combo_id}_Input');
                    var indexEl = document.getElementById('{combo_id}_index');
                    if (valEl) valEl.value = '0';
                    if (inputEl) inputEl.value = 'Tümü';
                    if (indexEl) indexEl.value = '0';
                """)
                print("  Gizli inputlar zorla güncellendi (fallback).")
            except Exception as e2:
                print(f"  Fallback da başarısız: {e2}")
        
        # Seçim doğrulaması
        try:
            current_val = self.driver.execute_script(f"""
                var inp = document.getElementById('{combo_id}_Input');
                return inp ? inp.value : 'UNKNOWN';
            """)
            print(f"  Doğrulama - Seçili statü: {current_val}")
        except Exception:
            pass
        
        # Arama butonuna tıkla (Ad/Soyad araması için doğru buton btnSearch3'tür)
        try:
            search_btn = self.driver.find_element(By.ID, "ctl00_MPane_m_130_696_ctnr_m_130_696_btnSearch3")
            self.driver.execute_script("arguments[0].click();", search_btn)
            print("  btnSearch3 butonuna tıklandı.")
        except Exception as e:
            print(f"  Arama butonu bulunamadı ({e}), Enter ile arama yapılıyor...")
            soyad_input.send_keys(Keys.ENTER)
        time.sleep(4)



    def match_and_get_detail_url(self, name, birth_date_str=None):
        """
        Arama sonuçlarından doğum tarihine göre (eğer varsa doğum yılı) eşleşen oyuncuyu bulur.
        birth_date_str: YYYY-MM-DD formatında (örn: 2011-06-15)
        Dönen değer: {'detail_url': str, 'matched_name': str, 'matched_birth_date': str} veya None
        """
        birth_year = None
        if birth_date_str:
            parts = birth_date_str.split('-')
            if len(parts) == 3:
                birth_year = parts[0] # YYYY kısmını al
                
        table_id = "ctl00_MPane_m_130_696_ctnr_m_130_696_rdgSonuclar_ctl01"
        try:
            table = self.driver.find_element(By.ID, table_id)
            rows = table.find_elements(By.TAG_NAME, "tr")
            # Satır 0 başlıktır, sonraki satırlar oyuncu verileridir
            player_rows = []
            for row in rows[1:]:
                cells = row.find_elements(By.XPATH, "./td | ./th")
                if len(cells) >= 5:
                    player_rows.append({
                        'lic_no': cells[0].text.strip(),
                        'name': cells[1].text.strip(),
                        'birth_place': cells[2].text.strip(),
                        'birth_date': cells[3].text.strip(), # dd.mm.yyyy formatı
                        'club': cells[4].text.strip(),
                        'status': cells[5].text.strip() if len(cells) > 5 else '',
                        'row_element': row
                    })
                    
            if not player_rows:
                print("  TFF sonuç tablosunda veri satırı bulunamadı.")
                return None
                
            print(f"  TFF sorgusunda {len(player_rows)} oyuncu bulundu.")
            
            # Eşleşen oyuncuyu bulalım
            matched_row = None
            
            # Eğer sadece 1 sonuç çıktıysa doğrudan eşleştir
            if len(player_rows) == 1:
                matched_row = player_rows[0]
            # Eğer birden fazla sonuç çıktıysa ve doğum yılı belirtilmişse doğum yılına göre filtrele
            elif birth_year and len(player_rows) > 1:
                for pr in player_rows:
                    pr_date_parts = pr['birth_date'].split('.')
                    if len(pr_date_parts) == 3 and pr_date_parts[2] == birth_year:
                        matched_row = pr
                        break
            # Eğer birden fazla sonuç var ve doğum yılı belirtilmemişse,
            # doğrudan None dönerek çakışma (conflict) mekanizmasını tetikleyelim.
            else:
                print(f"  Çakışma tespit edildi: {len(player_rows)} farklı oyuncu bulundu fakat doğum yılı belirtilmedi.")
                return None
                    
            if matched_row:
                # Satırdaki detay linkini al (Ad-Soyad hücresindeki a linki)
                link_el = matched_row['row_element'].find_element(By.XPATH, "./td[2]/a")
                detail_url = link_el.get_attribute("href")
                print(f"  Eşleşen Oyuncu: {matched_row['name']} (Doğum Tarihi: {matched_row['birth_date']}, Kulüp: {matched_row['club']})")
                return {
                    'detail_url': detail_url,
                    'matched_name': matched_row['name'],
                    'matched_birth_date': matched_row['birth_date']
                }
        except Exception as e:
            print("  Eşleştirme ve detay linki alma hatası:", e)
            
        return None

    def get_license_history(self, detail_url):
        """Oyuncu detay sayfasındaki lisans geçmişi tablosunu çeker."""
        print(f"  Oyuncu detayına gidiliyor: {detail_url}")
        self.driver.get(detail_url)
        time.sleep(3)
        
        license_history = []
        try:
            # Oynadığı Takım başlığı içeren tabloyu bulalım
            # TFF oyuncu sayfasındaki lisans geçmişi tablosu genellikle 'MasterTable_TFF_Contents' veya
            # 'OyuncuIstatistikDisplayTable' sınıflarına sahiptir. En güvenilir yöntem sınıfa göre bulmaktır.
            tables = self.driver.find_elements(By.CSS_SELECTOR, "table.MasterTable_TFF_Contents, table.OyuncuIstatistikDisplayTable")
            
            # Eğer sınıfa göre bulunamazsa alternatif olarak 'Oynad' metnini içeren tablolara (XPath ile) bakalım
            if not tables:
                tables = self.driver.find_elements(By.XPATH, "//table[.//th[contains(., 'Oynad')] or .//td[contains(., 'Oynad')]]")
                
            if not tables:
                print("  Lisans geçmişi tablosu bulunamadı.")
                return []
                
            table = tables[0]
            rows = table.find_elements(By.TAG_NAME, "tr")
            
            # İlk satırlar başlık olabilir, 'Oynad' metninin olduğu satırı bulup sonrasını parse edelim
            start_parse = False
            for row in rows:
                cells = row.find_elements(By.XPATH, "./td | ./th")
                cell_texts = [c.text.strip() for c in cells]
                
                if not cell_texts:
                    continue
                    
                if "Oynad" in cell_texts[0]:
                    start_parse = True
                    continue
                    
                if start_parse:
                    if len(cell_texts) >= 5:
                        club_name = cell_texts[0]
                        license_type = cell_texts[3]
                        issue_date = cell_texts[4]
                        
                        # Kulüp detay linkini alalım (ilk hücredeki link)
                        club_url = None
                        try:
                            club_link = row.find_element(By.XPATH, "./td[1]/a")
                            club_url = club_link.get_attribute("href")
                        except Exception:
                            pass
                            
                        license_history.append({
                            'club_name': club_name,
                            'license_type': license_type,
                            'issue_date': issue_date,
                            'club_url': club_url
                        })
                        
            print(f"  Toplam {len(license_history)} lisans kaydı çekildi.")
        except Exception as e:
            print("  Lisans geçmişi parse hatası:", e)
            
        return license_history

    def get_club_league_via_search(self, club_name):
        """
        Kulübün oynadığı ligi Google araması üzerinden tespit etmeye çalışır.
        Dönen değer: Lig ismi string veya None
        """
        if not club_name or club_name == "-":
            return None
            
        print(f"    Kulüp lig seviyesi aranıyor (Google/amatorfutbol.org): {club_name}...")
        
        # Google araması simüle et
        query = f"{club_name} amatorfutbol.org hangi ligde"
        search_url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
        self.driver.get(search_url)
        time.sleep(3)
        
        try:
            # Google sonuçlarındaki snippet metinlerini inceleyelim
            # Google'da snippet alanları genellikle class'ında 'VwiC3b' veya 'yD3wNb' içeren div'lerdir.
            snippets = self.driver.find_elements(By.CSS_SELECTOR, "div.VwiC3b, div.yD3wNb, div.BNeawe")
            
            combined_text = ""
            for s in snippets[:4]: # ilk 4 snippet'i birleştir
                combined_text += s.text.upper() + " "
                
            # Lig kelimelerini ara
            # BAL
            if "BOLGESEL AMATOR" in combined_text or "BAL LIGI" in combined_text or "BAL LİGİ" in combined_text.upper():
                print("      Arama Sonucu: BÖLGESEL AMATÖR LİG (BAL) tespit edildi.")
                return "Bölgesel Amatör Lig"
            # SAL
            if "SUPER AMATOR" in combined_text or "SÜPER AMATÖR" in combined_text.upper() or "SAL LIGI" in combined_text or "SAL LİGİ" in combined_text.upper():
                print("      Arama Sonucu: SÜPER AMATÖR LİG (SAL) tespit edildi.")
                return "Süper Amatör Lig"
            # 1. Amatör
            if "1. AMATOR" in combined_text or "1.AMATOR" in combined_text or "BİRİNCİ AMATÖR" in combined_text.upper():
                print("      Arama Sonucu: 1. AMATÖR LİG tespit edildi.")
                return "1. Amatör Lig"
            # 2. Amatör
            if "2. AMATOR" in combined_text or "2.AMATOR" in combined_text or "İKİNCİ AMATÖR" in combined_text.upper():
                print("      Arama Sonucu: 2. AMATÖR LİG tespit edildi.")
                return "2. Amatör Lig"
                
            # Profesyonel Ligler
            if any(k in combined_text for k in ["SUPER LIG", "SÜPER LİG", "1. LIG", "1. LİG", "2. LIG", "2. LİG", "3. LIG", "3. LİG"]):
                print("      Arama Sonucu: Profesyonel Lig tespit edildi.")
                return "Profesyonel Lig"
                
            print("      Arama Sonucu: Lig seviyesi arama metinlerinden çözülemedi. Varsayılan Amatör kabul edildi.")
        except Exception as e:
            print("      Lig arama hatası:", e)
            
        return "Amatör Lig (Bilinmeyen Seviye)"
