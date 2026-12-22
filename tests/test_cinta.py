from pathlib import Path


def test_o_entre_numeros_sale_pequena_y_periodo_par(monkeypatch):
    from PIL import Image
    from hofman.reels import cinta, detras
    pedidos = []

    def tinta(textos, *a, tope=None, **k):
        pedidos.append((textos, tope))
        return [(Image.new("L", (31 * len(t), 60), 255), tope) for t in textos]
    monkeypatch.setattr(detras, "tinta_js", tinta)
    im = cinta.dibujar([("Cupos", "#FFFFFF"), ("4 o 5 de mayo", "#FFEECC")], Path("x.js"), "X", "#222222", "#CC7755")
    assert pedidos[0][0] == ["CUPOS", "4", "5 DE MAYO"] and pedidos[1][0] == ["O"] and pedidos[1][1] < pedidos[0][1]
    assert im.width % 2 == 0 and im.height == 78
