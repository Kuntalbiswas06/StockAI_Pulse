from services.dedup import canonical_url, content_hash, similarity


def test_canonical_url_strips_tracking_and_normalises():
    a = canonical_url("HTTPS://Example.com/news/x/?utm_source=a&id=5#frag")
    b = canonical_url("https://example.com/news/x?id=5")
    assert a == b == "https://example.com/news/x?id=5"


def test_content_hash_ignores_case_punct_and_corporate_suffixes():
    assert content_hash("Kaynes Technology India Ltd.", "KAYNES", "Order Win!") == \
           content_hash("kaynes technology india limited", "kaynes", "order  win")


def test_similarity_high_for_rephrase_low_for_different():
    assert similarity("Kaynes bags Rs 500 crore order", "Kaynes Technology bags Rs 500 crore order") > 0.8
    assert similarity("Kaynes bags order", "TCS announces dividend") < 0.4
