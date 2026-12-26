# -- storage corners --------------------------------------------------------------------------------------------------
def test_query_follows_pagination(h, monkeypatch):
    h.put("ITEM#a", id="a")
    h.put("ITEM#b", id="b")
    real = h.t.query
    calls = []

    def paged(**kw):
        calls.append(kw)
        if "ExclusiveStartKey" not in kw:
            page = real(**kw)
            return {"Items": page["Items"][:1], "LastEvaluatedKey": {"PK": h.pk, "SK": "ITEM#a"}}
        return real(**kw)

    monkeypatch.setattr(h.t, "query", paged)
    assert len(h.query("ITEM#")) == 2 and len(calls) == 2
