from secondsmatter.config import password_matches


# Break caught: a deployment without APP_PASSWORD opens the chat to anyone with
# the public URL, or a wrong password gets through; either one spends the API
# budget (D26).
def test_password_gate_is_closed_without_a_password_and_rejects_a_wrong_one(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "")
    assert password_matches("") is False

    monkeypatch.setenv("APP_PASSWORD", "right")
    assert password_matches("wrong") is False
    assert password_matches("right") is True
