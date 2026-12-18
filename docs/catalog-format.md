# صيغة الفهرس (format 1)

- `catalog/manifest.json`: `{format, version, generated_at, channels[], latest[]}`.
  كل قناة: `id, title, title_en, photo, about, count, last{id,date,preview}, pages[], hashes[]`.
  `hashes[k]` بصمة محتوى الصفحة `pages[k]`: يعيد التطبيق تنزيل الصفحة متى تغيّرت بصمتها (منشور جديد أو معدّل أو محذوف).
- `catalog/channels/<id>/<k>.json`: مصفوفة منشورات، 200 لكل صفحة، الأقدم أولاً.
  الصفحة k تحوي الترتيب [200k, 200k+200) فلا تتغير الصفحات القديمة إلا بتعديل أو حذف.
- منشور: `id, channel, date, edited, text, entities[{t,o,l,url?}], tags, reply_to, youtube[], media[]`.
- وسيط: `kind(image|audio|video|document), url, mime, size, duration, w, h, thumb, name, title, performer`.
- `entities.o/l` بوحدات UTF-16 كما في تليجرام.
- القاعدة: **الإضافة فقط**. أي تغيير يكسر القراءة يرفع `format`.
- `_digest` في المانيفست داخلي لتثبيت `version` ويتجاهله التطبيق.
