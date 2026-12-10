"""Bot interface language, per student (the 🌐 Language button; kept in store.py's "lang" section). Like the
web app's lib/i18n.tsx, each English string is its own key and anything missing from AM stays in
English. Covers the menu buttons and the welcome and help messages; the rest of the bot is still English."""

from telegram_bot import store as bot_store

AM = {
    "📝 Practice": "📝 ልምምድ",
    "📊 Progress": "📊 እድገት",
    "🎓 ESSLCE past papers": "🎓 ያለፉ የESSLCE ፈተናዎች",
    "❓ Ask the textbook": "❓ መጽሐፉን ይጠይቁ",
    "📷 Exam question": "📷 የፈተና ጥያቄ",
    "⏰ Reminders": "⏰ ማስታወሻዎች",
    "💳 My status": "💳 የእኔ ሁኔታ",
    "🛒 Subscribe": "🛒 ይመዝገቡ",
    "🔐 Login": "🔐 ግባ",
    "🚪 Logout": "🚪 ውጣ",
    "🆘 Help": "🆘 እገዛ",
    "🌐 Language": "🌐 ቋንቋ",
    "👤 Account": "👤 መለያ",
    "🛠 Admin": "🛠 አስተዳዳሪ",
    "📤 Send payment receipt": "📤 የክፍያ ደረሰኝ ይላኩ",
    "🌙 Today's group practice": "🌙 የዛሬው የቡድን ልምምድ",
    "Your account:": "የእርስዎ መለያ፦",
    (
        "Welcome to the Ethiopian Student Helper! Everything is on the buttons at the bottom of the chat.\n\n"
        "Tip: tap 🔐 Login once even if you already use the app. It links this chat to your account, which "
        "is also what lets you reset your password from the app if you ever forget it."
    ): (
        "እንኳን ወደ የኢትዮጵያ ተማሪዎች ረዳት በደህና መጡ! ሁሉም ነገር ከውይይቱ በታች ባሉት ቁልፎች ላይ ነው።\n\n"
        "ጠቃሚ ምክር፦ መተግበሪያውን ቢጠቀሙም አንድ ጊዜ 🔐 ግባ የሚለውን ይጫኑ። ይህን ውይይት ከመለያዎ ጋር ያገናኛል፣ "
        "የይለፍ ቃልዎን ቢረሱም ከመተግበሪያው ዳግም ለማስጀመር የሚያስችለውም ይህ ነው።"
    ),
    (
        "Use the buttons at the bottom of the chat. Not logged in yet? Tap 🔐 Login. "
        "Have a question about your textbook? Tap ❓ Ask the textbook."
    ): (
        "ከውይይቱ በታች ያሉትን ቁልፎች ይጠቀሙ። ገና አልገቡም? 🔐 ግባ የሚለውን ይጫኑ። "
        "ስለ መጽሐፍዎ ጥያቄ አለዎት? ❓ መጽሐፉን ይጠይቁ የሚለውን ይጫኑ።"
    ),
    "👇 Everything is on the buttons below now.": "👇 አሁን ሁሉም ነገር ከታች ባሉት ቁልፎች ላይ ነው።",
    "Follow our channel for updates and study tips:\n{url}": "ለዜናና የጥናት ምክሮች ቻናላችንን ይከታተሉ፦\n{url}",
    "Developed by Dawit and Betsinat.": "ያዘጋጁት ዳዊት እና ብጽናት ናቸው።",
    "Choose your language:": "ቋንቋ ይምረጡ፦",
    "Language set to English.": "Language set to English.",
    "Language set to Amharic.": "ቋንቋው ወደ አማርኛ ተቀይሯል።",
}


def tr(uid: int, text: str, **values) -> str:
    out = AM.get(text, text) if bot_store.get_store().get_lang(uid) == "am" else text
    for key, value in values.items():
        out = out.replace("{" + key + "}", str(value))
    return out
