import os
import asyncio
import requests
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import google.generativeai as genai

# .env dosyasındaki anahtarları yükle
load_dotenv()
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
EBIRD_API_KEY = os.getenv("EBIRD_API_KEY")

# Gemini AI modelini yapılandır
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('models/gemini-2.5-flash')

# eBird verisini çekmek için fonksiyon
def get_ebird_data(scientific_name):
    if not EBIRD_API_KEY: return None
    try:
        # Gelen bilimsel adı istenmeyen karakterlerden temizle
        clean_name = scientific_name.replace("*", "").strip()
        formatted_name = clean_name.replace(" ", "+")
        url = f"https://api.ebird.org/v2/ref/taxonomy/ebird?species={formatted_name}&fmt=json&locale=tr"
        headers = {"X-eBirdApiToken": EBIRD_API_KEY}
        response = requests.get(url, headers=headers, timeout=5)
        response.raise_for_status()
        data = response.json()
        if data:
            bird_info = data[0]
            return {"name": bird_info.get("comName"), "sciName": bird_info.get("sciName")}
        return None
    except requests.exceptions.RequestException as e:
        print(f"eBird API hatası: {e}")
        return None

# /start komutu
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await update.message.reply_html(
        f"Merhaba {user.mention_html()}! Ben senin eBird destekli ornitolog asistanınım. 🧐\n\n"
        f"Bana Türkiye'de çektiğin bir kuş fotoğrafı gönder, türünü doğrulayıp içerik hazırlayayım."
    )

# Fotoğraf gönderildiğinde çalışacak ana fonksiyon
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Harika! 📸 Coğrafi konuma göre analiz edip eBird ile doğruluyorum...")

    try:
        photo_file = await update.message.photo[-1].get_file()
        photo_bytes = await photo_file.download_as_bytearray()
        
        image_part = { "mime_type": "image/jpeg", "data": bytes(photo_bytes) }
        
        prompt_text = """
        Sen, Türkiye'deki kuş türleri konusunda uzmanlaşmış bir ornitolog ve sosyal medya metin yazarısın.
        ANALİZ SÜRECİ:
        1. Bu fotoğraf Türkiye'de çekilmiştir. Bu coğrafi bilgiyi kullanarak, fotoğraftaki kuşun türünü en yüksek doğrulukla teşhis et.
        2. Kuşun BİLİMSEL ADINI (LATİNCE) bul.
        3. Fotoğrafın atmosferine uygun, 1-2 cümlelik kısa bir öykü yaz.
        4. Teşhis ettiğin kuş hakkında, 1 cümlelik, ilgi çekici ve az bilinen bir bilgi yaz.
        ÇIKTI FORMATI:
        Tüm bu bilgileri, aralarına '|||SEPARATOR|||' koyarak şu formatta tek bir metin olarak ver:
        Öykü: [1-2 Cümlik Kısa Öykü]
        |||SEPARATOR|||
        Bilimsel Ad: [Kuşun Bilimsel Adı]
        |||SEPARATOR|||
        İlginç Bilgi: [1 Cümlik İlgi Çekici Bilgi]
        """
        
        response = model.generate_content([prompt_text, image_part])
        response_parts = response.text.strip().split('|||SEPARATOR|||')

        if len(response_parts) != 3:
            raise Exception(f"AI'den beklenen 3 parçalı format alınamadı. Gelen cevap: {response.text}")

        story = response_parts[0].replace("Öykü:", "").strip()
        scientific_name = response_parts[1].replace("Bilimsel Ad:", "").strip()
        interesting_fact = response_parts[2].replace("İlginç Bilgi:", "").strip()

        ebird_data = get_ebird_data(scientific_name)

        if ebird_data and ebird_data.get("name"):
            bird_name = ebird_data["name"]
            bird_sci_name = ebird_data["sciName"]
        else:
            bird_name = scientific_name.replace("*", "").strip() # Fallback için de temizle
            bird_sci_name = ""
            interesting_fact = "Tür, eBird veritabanında doğrulanamadı."
        
        # Hashtag için bilimsel isimleri temizle
        clean_sci_name_parts = [part.replace("*", "") for part in bird_sci_name.split(' ')]
        hashtags_list = [
            f"#{bird_name.replace(' ', '')}", f"#{clean_sci_name_parts[0]}",
            "#KusFotografciligi", "#BirdPhotography", "#Ornitoloji", "#Birdwatching", 
            "#WildlifePhotography", "#VahsiYasam", "#NaturePhotography", "#DogaFotografciligi", 
            "#BirdsofInstagram", "#Birder", "#Nature", "#CanonPhotography", "#TürkiyeKuşları",
            "#YourShotPhotographer", "#NatGeoWild", "#AnimalPlanet", "#BestBirdShots",
            "#Birding", "#KuşGözlemi", "#Doğa", "#Kuşlar"
        ]
        # Eğer ikinci bir bilimsel isim varsa onu da ekle (nadiren olur)
        if len(clean_sci_name_parts) > 1:
            hashtags_list.insert(2, f"#{clean_sci_name_parts[1]}")

        hashtags = " ".join(hashtags_list)

        instagram_post = (
            f"{story}\n\n"
            f"🐦 {bird_name} ({bird_sci_name}): {interesting_fact}\n\n"
            f"📸 Canon R5 & RF 100-400\n\n"
            f"{hashtags}"
        )
        
        music_suggestion = "Bu karenin atmosferine uygun müzik ilhamı 🎶\n\nÖneri 1: The Album Leaf\nÖneri 2: Nils Frahm"

        await update.message.reply_text(instagram_post)
        await update.message.reply_text(music_suggestion)

    except Exception as e:
        print(f"Hata oluştu: {e}")
        await update.message.reply_text("Üzgünüm, bir sorunla karşılaştım. Lütfen terminaldeki hata mesajını kontrol edin.")

def main() -> None:
    print("Onarılmış, eBird destekli bot başlatılıyor...")
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.run_polling()

if __name__ == "__main__":
    main()