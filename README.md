# badr-data

يقرأ قنوات تليجرام الرسمية للشيخ عبد الرزاق البدر كل 30 دقيقة، وينسخ وسائطها إلى Cloudflare R2،
وينشر فهرساً ثابتاً يقرؤه التطبيق من GitHub Pages. صيغة الفهرس: `docs/catalog-format.md`.

## الأسرار (Settings ← Secrets and variables ← Actions)
`TG_API_ID`, `TG_API_HASH`, `TG_SESSION`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `MEDIA_BASE_URL`.
لا تُكتب في أي ملف ولا تُرسل في محادثة.

## القنوات
يقرأ المجلد `folder` في `config/channels.json` (رابط t.me/addlist/…) فأي قناة تُضاف إليه تظهر وحدها.
قناة منفردة: أضفها في `channels` كـ `{"username": "…", "title_en": "…"}`. أسماء إنجليزية لقنوات المجلد: `titles_en`.

## إخفاء منشور أو قناة
في `config/rules.json`: `{"exclude": ["tg:<قناة>/<رقم>", "channel:<قناة>"]}`.

## التشغيل
- محلياً (مسح الحجم فقط): `python -m badr_sync survey`
- النسخ الأول: Actions ← sync ← Run workflow ← `full` و`budget_minutes=330`، ويُكرَّر حتى ينتهي.
- التنبيه: بريد GitHub عند فشل التشغيل.

## أمان جلسة تليجرام
`TG_SESSION` تعطي صلاحية حسابك. تُنشأ بـ `scripts/make_tg_session.py` على جهازك، وتُلصق في Secrets فقط.
لإبطالها: تليجرام ← الإعدادات ← الأجهزة ← إنهاء الجلسة.
