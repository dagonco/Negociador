from negotiator.settings import PORT_VARIABLE, port


def test_the_port_is_8080_unless_the_environment_says_otherwise(monkeypatch):
    monkeypatch.delenv(PORT_VARIABLE, raising=False)
    assert port() == 8080

    monkeypatch.setenv(PORT_VARIABLE, "8081")
    assert port() == 8081
