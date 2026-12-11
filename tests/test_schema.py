import pytest
from motor.schema import RoteiroError, validar_roteiro

def base():
    return {"cenas": [{"imagem": "cena.jpg", "texto": "Olá", "duracao": 4}]}

def test_roteiro_valido():
    validar_roteiro(base())

def test_exige_cenas():
    with pytest.raises(RoteiroError):
        validar_roteiro({"cenas": []})

def test_duracao_positiva():
    data = base()
    data["cenas"][0]["duracao"] = 0
    with pytest.raises(RoteiroError):
        validar_roteiro(data)

def test_movimento_invalido():
    data = base()
    data["cenas"][0]["movimento"] = "voar"
    with pytest.raises(RoteiroError):
        validar_roteiro(data)
