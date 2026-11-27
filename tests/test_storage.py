from badr_sync.storage import R2Store


class NotFound(Exception):
    response = {"Error": {"Code": "404"}}


class FakeS3:
    def __init__(self):
        self.objects, self.put_count, self.extra = {}, 0, {}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise NotFound()

    def upload_file(self, filename, Bucket, Key, ExtraArgs=None):
        self.objects[Key] = open(filename, "rb").read()
        self.put_count += 1
        self.extra[Key] = ExtraArgs


def test_same_content_uploaded_once(tmp_path):
    s3 = FakeS3()
    a, b = tmp_path / "a.mp3", tmp_path / "b.mp3"
    a.write_bytes(b"x" * 100)
    b.write_bytes(b"x" * 100)
    s = R2Store(s3, "badr-media", "https://media.example.org")
    fa, fb = s.put_file(a, "audio/mpeg"), s.put_file(b, "audio/mpeg")
    assert fa.key == fb.key and s3.put_count == 1 and fa.url == "https://media.example.org/" + fa.key


def test_bytes_untouched_and_headers(tmp_path):
    s3 = FakeS3()
    p = tmp_path / "k.pdf"
    p.write_bytes(b"%PDF-1.4 data")
    f = R2Store(s3, "b", "https://m").put_file(p, "application/pdf")
    assert s3.objects[f.key] == b"%PDF-1.4 data" and f.size == 13
    assert s3.extra[f.key]["ContentType"] == "application/pdf" and "immutable" in s3.extra[f.key]["CacheControl"]
