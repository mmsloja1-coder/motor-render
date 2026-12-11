from motor.schema import validate_script, ValidationError

def valid_data():
    return {
        "meta": {"titulo":"Teste", "duracao_s":5, "plataforma":"reels", "formato":"1080x1920", "fps":30},
        "cenas":[{"id":"hook","inicio_s":0,"fim_s":5,"asset":"fake.png","movimento":"zoom_lento"}],
        "narracao":{"texto":"Olá mundo","voz":"pt-BR","velocidade":1.0},
        "legendas":{"estilo":"branco_com_contorno","max_palavras_por_cartao":4},
        "sfx":[],
        "loop":{"modo":"cauda_primeiro_frame","cauda_s":1},
        "creditos":{"texto":"Editado por Muse 🎬","tempo_s":4}
    }

def test_valid_structure_without_filesystem():
    validate_script(valid_data())

def test_scene_requires_motion():
    data = valid_data()
    del data["cenas"][0]["movimento"]
    try:
        validate_script(data)
    except ValidationError as exc:
        assert "movimento" in str(exc)
    else:
        assert False, "deveria rejeitar cena sem movimento"
