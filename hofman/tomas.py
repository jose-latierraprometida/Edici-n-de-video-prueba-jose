"""Biblioteca de tomas propias: lee una carpeta de videos, la parte en tomas útiles y deja buscarlas en español.

  leer(carpeta, biblioteca)      mira cada video una sola vez y anota sus tomas en tomas.json, con hojas de contacto
  describir(biblioteca, {id: texto})   lo que Claude ve en las hojas; pesa más que lo que adivina el Mac
  buscar(biblioteca, "manos picando cebolla", n)

Lo que se ve lo reconoce Vision (viene con macOS) con un programita de Swift que se compila una vez en
~/.cache/hofman. Sin swiftc la biblioteca funciona igual: medidas, colores, hojas y descripciones propias.
Los videos solo se leen; todo lo que se escribe va en la carpeta de la biblioteca.
"""
from __future__ import annotations

import contextlib
import fcntl
import fnmatch
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import cv2
import numpy as np

from .medios import exigir, tamano
from .proyecto import RAIZ
from .reels.archivos import firma, guardar_json

VERSION = 1
VIDEOS = {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".mts", ".webm"}
FPS = 8               # cuadros por segundo que se miran
LADO = 960            # lado largo al decodificar
MIN_TOMA = 0.8        # segundos: menos que esto no sirve como toma
MAX_TOMA = 60.0
CACHE = Path.home() / ".cache" / "hofman"

# ---------------------------------------------------------------- lo que se ve (Vision)
SWIFT = r"""
import Foundation
import Vision
import ImageIO

// Una ruta de imagen por línea en la entrada; una línea JSON por imagen en la salida.
while let ruta = readLine() {
    var r: [String: Any] = ["ruta": ruta]
    autoreleasepool {
        guard let f = CGImageSourceCreateWithURL(URL(fileURLWithPath: ruta) as CFURL, nil),
              let im = CGImageSourceCreateImageAtIndex(f, 0, nil) else { r["error"] = "no abre"; return }
        // Entera y en tres cuadrados: lo pequeño (una cebolla en la tabla) se reconoce mejor de cerca.
        let w = im.width, h = im.height, l = min(w, h)
        var trozos = [im]
        for i in 0..<3 {
            let c = CGRect(x: (w - l) * i / 2, y: (h - l) * i / 2, width: l, height: l)
            if w != h, let t = im.cropping(to: c) { trozos.append(t) }
        }
        var etiquetas: [String: Float] = [:]
        for t in trozos {
            let q = VNClassifyImageRequest()
            try? VNImageRequestHandler(cgImage: t).perform([q])
            for o in q.results ?? [] where o.confidence > 0.08 {
                etiquetas[o.identifier] = max(etiquetas[o.identifier] ?? 0, o.confidence)
            }
        }
        let caras = VNDetectFaceRectanglesRequest(), manos = VNDetectHumanHandPoseRequest(), texto = VNRecognizeTextRequest()
        manos.maximumHandCount = 6
        texto.recognitionLanguages = ["es-ES", "en-US"]
        for q in [caras, manos, texto] as [VNRequest] { try? VNImageRequestHandler(cgImage: im).perform([q]) }
        r["etiquetas"] = etiquetas.mapValues { Double($0) }
        r["caras"] = (caras.results ?? []).filter { $0.confidence > 0.7 }.map {
            [$0.boundingBox.midX, 1 - $0.boundingBox.midY, $0.boundingBox.width, $0.boundingBox.height].map { Double($0) } }
        r["manos"] = (manos.results ?? []).filter { $0.confidence > 0.5 }.count
        r["texto"] = (texto.results ?? []).compactMap { $0.topCandidates(1).first }.filter { $0.confidence >= 0.5 }.map { $0.string }
    }
    print(String(data: try! JSONSerialization.data(withJSONObject: r), encoding: .utf8)!)
    fflush(stdout)
}
"""


def ayudante() -> Path | None:
    """Programa de Vision, compilado la primera vez (con el Mac ocupado puede tardar un par de minutos)."""
    destino = CACHE / f"vision_{hashlib.sha1(SWIFT.encode()).hexdigest()[:10]}"
    if destino.exists():
        return destino
    if not shutil.which("swiftc"):
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        (Path(d) / "vision.swift").write_text(SWIFT, encoding="utf-8")
        try:
            r = subprocess.run(["swiftc", str(Path(d) / "vision.swift"), "-o", f"{d}/vision"],
                               capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode:
            return None
        os.replace(f"{d}/vision", destino)
    return destino


def _mirar(fotos: list[Path], programa: Path | None) -> dict[str, dict]:
    """{ruta: {etiquetas, caras, manos, texto}}. Sin programa o si falla, vacío."""
    if not programa or not fotos:
        return {}
    try:
        r = subprocess.run([str(programa)], input="\n".join(map(str, fotos)) + "\n", capture_output=True, text=True,
                           timeout=60 + 10 * len(fotos))
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return {d["ruta"]: d for d in map(json.loads, r.stdout.splitlines()) if "error" not in d}


# Etiquetas de Vision (inglés) → español. Las que falten quedan en inglés.
ESPANOL = dict(p.strip().split("=") for p in """
adult=adulto, people=persona, child=niño, baby=bebé, teen=adolescente, crowd=multitud, bride=novia, groom=novio, singer=cantante,
clown=payaso, acrobat=acróbata, ballet_dancer=bailarina, bridesmaid=dama de honor, entertainer=artista, animal=animal,
mammal=mamífero, dog=perro, cat=gato, adult_cat=gato, kitten=gatito, canine=perro, feline=felino, bird=pájaro, horse=caballo,
cow=vaca, pig=cerdo, sheep=oveja, goat=cabra, donkey=burro, rabbit=conejo, deer=venado, fish=pez, butterfly=mariposa, bee=abeja,
insect=insecto, ant=hormiga, spider=araña, spiderweb=telaraña, snake=serpiente, frog=rana, lizard=lagarto, turtle=tortuga,
squirrel=ardilla, owl=búho, eagle=águila, hummingbird=colibrí, parrot=loro, poultry=ave de corral, swan=cisne, dove=paloma,
pigeon=paloma, dragonfly=libélula, ladybug=mariquita, snail=caracol, caterpillar=oruga, moth=polilla, bear=oso, lion=león,
tiger=tigre, elephant=elefante, llama=llama, whale=ballena, dolphin=delfín, shark=tiburón, jellyfish=medusa, worm=lombriz,
beehive=colmena, beekeeping=apicultura, nest=nido, birdhouse=casa de pájaros, reptile=reptil, rodent=roedor, hamster=hámster,
fishtank=pecera, fishbowl=pecera, aquarium=acuario, coral_reef=arrecife, food=comida, fruit=fruta, vegetable=verdura, meat=carne,
seafood=mariscos, bread=pan, white_bread=pan blanco, baked_goods=panadería, bruschetta=tostada bruschetta, sandwich=sándwich,
bagel=pan bagel, croissant=croissant, naan=pan plano, pretzel=pretzel, biscuit=galleta, cookie=galleta, biscotti=galleta,
cake=torta pastel, cake_regular=torta pastel, birthday_cake=torta de cumpleaños, wedding_cake=torta de bodas,
cheesecake=torta de queso, cupcake=cupcake, muffin=muffin, brownie=brownie, pastry=hojaldre, pie=tarta, donut=dona,
waffle=waffle, pancake=pancake, crepe=crepe, scone=panecito, dessert=postre, frozen_dessert=postre helado, ice_cream=helado,
popsicle=paleta, pudding=pudín, flan=flan, tiramisu=tiramisú, candy=dulce, candy_other=dulce, candy_cane=bastón de caramelo,
caramel=caramelo, chocolate=chocolate, chocolate_chip=chispas de chocolate, marshmallow=masmelo, lollipop=chupeta,
jello=gelatina, jelly=mermelada, honey=miel, sugar_cube=azúcar, butter=mantequilla, cheese=queso, yogurt=yogur, egg=huevo,
fried_egg=huevo frito, scrambled_eggs=huevos revueltos, omelet=omelette, yolk=yema, bacon=tocineta, ham=jamón, sausage=salchicha,
salami=salami, pepperoni=pepperoni, hotdog=perro caliente, hamburger=hamburguesa, fries=papas fritas, pizza=pizza, pasta=pasta,
spaghetti=espagueti, ramen=ramen, soup=sopa, stir_fry=salteado, salad=ensalada, coleslaw=ensalada de repollo, rice=arroz,
risotto=risotto, paella=paella, sushi=sushi, taco=taco, burrito=burrito, quesadilla=quesadilla, nachos=nachos, tortilla=tortilla,
kebab=pincho, curry=curry, dumpling=empanadita, samosa=empanadita, springroll=rollito, tempura=tempura, beef=carne de res,
steak=bistec, spareribs=costillas, meatball=albóndiga, fried_chicken=pollo frito, grilled_chicken=pollo asado,
rotisserie=pollo asado, salmon=salmón, tuna=atún, sardine=sardina, crab=cangrejo, lobster=langosta, oyster=ostra,
mussel=mejillón, clam=almeja, shellfish=mariscos, shellfish_prepared=mariscos, antipasti=entrada picada, tapas=tapas pasabocas,
caprese=ensalada caprese, casserole=guiso, fondue=fondue, hummus=hummus, guacamole=guacamole, condiment=condimento salsa,
seasonings=especias condimentos, spice=especia, mustard=mostaza, pickle=pepinillo, onion=cebolla, tomato=tomate, garlic=ajo,
potato=papa, carrot=zanahoria, celery=apio, lettuce=lechuga, spinach=espinaca, broccoli=brócoli, cauliflower=coliflor,
cucumber=pepino, zucchini=calabacín, eggplant=berenjena, bell_pepper=pimentón, pepper_veggie=pimentón ají, jalapeno=ají jalapeño,
habanero=ají, corn=maíz mazorca, pea=arveja, bean=fríjol, green_beans=habichuela, mushroom=champiñón hongo, pumpkin=calabaza,
radish=rábano, beet=remolacha, turmeric=cúrcuma, asparagus=espárrago, artichoke=alcachofa, arugula=rúgula, avocado=aguacate,
herb=hierbas aromáticas, cilantro=cilantro, rosemary=romero, dill=eneldo, chives=cebollín, leek=puerro, lemongrass=limonaria,
nut=nuez, almond=almendra, peanut=maní, cashew=marañón, pistachio=pistacho, seed=semilla, sesame=ajonjolí,
sunflower_seeds=semillas de girasol, grain=grano, wheat=trigo, cereal=cereal, oatmeal=avena, quinoa=quinua,
popcorn=crispetas palomitas, coconut=coco, apple=manzana, banana=banano, oranges=naranja, citrus_fruit=cítrico, lemon=limón,
lime=limón, grapefruit=toronja, mandarine=mandarina, strawberry=fresa, berry=frutos rojos, blueberry=arándano,
raspberry=frambuesa, blackberry=mora, cherry=cereza, grape=uva, watermelon=sandía, melon=melón, cantaloupe=melón, pineapple=piña,
mango=mango, papaya=papaya, peach=durazno, pear=pera, plum=ciruela, apricot=albaricoque, kiwi=kiwi, guava=guayaba,
passionfruit=maracuyá, pomegranate=granada, fig=higo, starfruit=carambola, persimmon=caqui, lychee=lichi, drink=bebida,
liquid=líquido, water=agua, coffee=café, coffee_bean=grano de café, tea_drink=té, juice=jugo, juicer=exprimidor, smoothie=batido,
milkshake=malteada, soda=gaseosa, beer=cerveza, wine=vino, red_wine=vino tinto, white_wine=vino blanco,
sparkling_wine=champaña vino espumoso, wine_bottle=botella de vino, liquor=licor, cocktail=coctel, margarita=margarita coctel,
martini=martini coctel, mojito=mojito coctel, sangria=sangría, tequila=tequila, bubble_tea=té de burbujas, ice=hielo,
kitchen=cocina, kitchen_room=cocina, kitchen_countertop=mesón de cocina, kitchen_sink=lavaplatos, kitchen_faucet=grifo de cocina,
kitchen_oven=horno, oven=horno, toaster_oven=horno tostador, toaster=tostadora, stove=estufa, microwave=microondas,
refrigerator=nevera, dishwasher=lavavajillas, blender=licuadora, kettle=tetera hervidor, teapot=tetera,
appliance=electrodoméstico, cookware=ollas sartén, pan=sartén, pot_cooking=olla, steamer_cookware=vaporera, grill=parrilla,
cutting_board=tabla de cortar, knife=cuchillo, fork=tenedor, spoon=cuchara, utensil=utensilio cubierto, spatula=espátula,
ladle=cucharón, whisk=batidor, grater=rallador, rolling_pin=rodillo, corkscrew=sacacorchos, chopsticks=palillos,
tableware=vajilla, housewares=utensilios de casa, plate=plato, bowl=tazón bol, cup=taza, mug=taza pocillo, drinking_glass=vaso,
raw_glass=vidrio, bottle=botella, jar=frasco, jug=jarra, decanter=decantador, thermos=termo, straw_drinking=pitillo,
container=recipiente, basket_container=canasta, bucket=balde, cardboard_box=caja de cartón, carton=cartón, bag=bolsa,
paper_bag=bolsa de papel, sack=costal, barrel=barril, crate=cajón, cakestand=base de torta, table=mesa, desk=escritorio,
chair=silla, chair_other=silla, armchair=sillón, folding_chair=silla plegable, swivel_chair=silla giratoria, stool=butaca,
bench=banca, seat=asiento, sofa=sofá, chaise=diván, furniture=mueble, cabinet=gabinete, bookshelf=biblioteca estante,
closet=clóset, bed=cama, bedding=ropa de cama, bedroom=habitación cuarto, pillow=almohada cojín, crib=cuna, curtain=cortina,
lamp=lámpara, light=luz, light_bulb=bombillo, chandelier=candelabro, candle=vela, candlestick=candelero, lantern=farol,
clock=reloj, watch=reloj, frame=marco cuadro, vase=florero, door=puerta, window=ventana, stairs=escaleras, roof=techo,
balcony=balcón, porch=porche, patio=patio, deck=terraza, fence=cerca, chimney=chimenea, fireplace=chimenea, brick=ladrillo,
brick_oven=horno de leña, arch=arco, dome=cúpula, pergola=pérgola, house_single=casa, domicile=casa, apartment=apartamento,
building=edificio, structure=construcción, interior_room=interior, living_room=sala, dining_room=comedor, bathroom=baño,
bathroom_room=baño, bathroom_faucet=grifo del baño, bath=bañera, shower=ducha, toilet_seat=inodoro, washbasin=lavamanos,
jacuzzi=jacuzzi, laundry_machine=lavadora, vacuum=aspiradora, broom=escoba, mop=trapeador, iron_clothing=plancha,
electric_fan=ventilador, trash_can=caneca basura, garage=garaje, cellar=bodega, office_supplies=papelería, decoration=decoración,
decorative_plant=planta decorativa, christmas_tree=árbol de navidad, christmas_decoration=decoración de navidad,
wreath=corona navideña, balloon=globo, gift=regalo, celebration=celebración, ceremony=ceremonia, wedding=boda,
graduation=graduación, parade=desfile, carnival=carnaval, fireworks=fuegos artificiales, sparkler=bengala, plant=planta,
flower=flor, flower_arrangement=arreglo floral, bouquet=ramo de flores, blossom=flor, rose=rosa, sunflower=girasol,
daisy=margarita flor, orchid=orquídea, lily=lirio, tulip=tulipán, carnation=clavel, dahlia=dalia, marigold=caléndula,
begonia=begonia, petunia=petunia, cactus=cactus, ferns=helecho, ivy=hiedra, moss=musgo, clover=trébol, foliage=follaje hojas,
vegetation=vegetación, grass=pasto césped, shrub=arbusto, tree=árbol, branch=rama, palm_tree=palma, bonsai=bonsái,
eucalyptus_tree=eucalipto, evergreen=pino, maple_tree=arce, oak_tree=roble, willow=sauce, garden=jardín,
greenhouse=invernadero vivero, orchard=huerto, farm=finca granja, agriculture=agricultura cultivo, vineyard=viñedo,
rice_field=arrozal, watering_can=regadera, sprinkler=aspersor, wheelbarrow=carretilla, land=terreno, straw_hay=heno,
outdoor=exterior aire libre, sky=cielo, blue_sky=cielo azul, cloudy=nubes nublado, night_sky=cielo nocturno noche,
daytime=de día, sunset_sunrise=atardecer amanecer, sun=sol, moon=luna, celestial_body=astro, rainbow=arcoíris, storm=tormenta,
thunderstorm=tormenta eléctrica, lightning=rayo, haze=neblina, snow=nieve, fire=fuego, flame=llama fuego, embers=brasas,
mountain=montaña, hill=colina, cliff=acantilado, canyon=cañón, cave=cueva, volcano=volcán, rocks=rocas piedras, forest=bosque,
jungle=selva, desert=desierto, sand=arena, sand_dune=duna, beach=playa, shore=orilla, ocean=mar océano, island=isla, lake=lago,
river=río, creek=quebrada arroyo, waterfall=cascada, water_body=cuerpo de agua, waterways=canal, wetland=humedal, pool=piscina,
fountain=fuente, dam=represa, bridge=puente, dock=muelle, harbour=puerto, lighthouse=faro, park=parque,
playground=parque infantil, path=sendero camino, trail=sendero, dirt_road=carretera destapada, road=carretera,
road_other=carretera, street=calle, sidewalk=andén acera, crosswalk=paso de cebra, alley=callejón, driveway=entrada de carros,
parking_lot=parqueadero, traffic_light=semáforo, street_sign=señal de calle, sign=letrero aviso, billboards=valla,
storefront=vitrina local, interior_shop=tienda, restaurant=restaurante, bar=bar, nightclub=discoteca, hospital=hospital,
classroom=salón de clase, library=biblioteca, museum=museo, theater=teatro, auditorium=auditorio, stadium=estadio,
castle=castillo, tower=torre, belltower=campanario, skyscraper=rascacielos, cityscape=ciudad, barn=granero, shed=cobertizo,
tent=carpa, camping=campamento, hammock=hamaca, airport=aeropuerto, train_station=estación de tren, ruins=ruinas,
monument=monumento, statue=estatua, fairground=feria, amusement_park=parque de diversiones, circus=circo, vehicle=vehículo,
automobile=carro auto, engine_vehicle=vehículo, car=carro auto, sportscar=carro deportivo, convertible=convertible carro,
suv=camioneta, jeep=jeep campero, van=van, truck=camión, bus=bus, motorcycle=moto, bicycle=bicicleta, scooter=patineta scooter,
train=tren, train_real=tren, track_rail=riel, airplane=avión, aircraft=avión, helicopter=helicóptero, drone_machine=dron,
boat=bote lancha, sailboat=velero, rowboat=bote de remos, canoe=canoa, kayak=kayak, cruise_ship=crucero, watercraft=embarcación,
tractor=tractor, ambulance=ambulancia, police_car=patrulla, firetruck=camión de bomberos, tire=llanta, wheel=rueda,
license_plate=placa, car_seat=silla de carro, cableway=teleférico, wheelchair=silla de ruedas, stroller=coche de bebé,
clothing=ropa, apron=delantal, jacket=chaqueta, hoodie=buzo, jeans=jeans pantalón, gown=vestido de gala,
wedding_dress=vestido de novia, suit=traje, tuxedo=esmoquin, necktie=corbata, bowtie=corbatín, scarf=bufanda, hat=sombrero,
beanie=gorro, cowboy_hat=sombrero vaquero, sunhat=sombrero, sombrero=sombrero, headgear=gorro, helmet=casco,
hardhat=casco de obra, glove=guante, glove_other=guante, sock=medias, shoes=zapatos, footwear=calzado zapatos,
sneaker=tenis zapatos, boot=botas, sandal=sandalias, high_heel=tacones, swimsuit=vestido de baño, bathrobe=bata, costume=disfraz,
lab_coat=bata de laboratorio, mask=máscara tapabocas, eyeglasses=gafas, sunglasses=gafas de sol, optical_equipment=lentes,
jewelry=joyas, purse=bolso cartera, backpack=morral mochila, wallet=billetera, luggage=equipaje maleta, suitcase=maleta,
briefcase=maletín, umbrella=paraguas sombrilla, textile=tela, yarn=lana, sewing=costura, clothesline=tendedero,
clothespin=gancho de ropa, tattoo=tatuaje, henna=henna, cosmetic_tool=maquillaje, polka_dots=puntos lunares,
consumer_electronics=electrónica, computer=computador, laptop=portátil computador, computer_monitor=pantalla monitor,
computer_keyboard=teclado, computer_mouse=mouse, computer_tower=computador, phone=teléfono celular,
television=televisor pantalla, screenshot=captura de pantalla, camera=cámara, tripod=trípode, microphone=micrófono,
headphones=audífonos, speakers_music=parlante, stereo=equipo de sonido, printer=impresora, gamepad=control de videojuego,
videogame=videojuego, calculator=calculadora, circuit_board=circuito, cord=cable, spotlight=reflector, dial=perilla,
machine=máquina, solar_panel=panel solar, turntable=tocadiscos, record=vinilo disco, cd=disco cd, book=libro, magazine=revista,
newspaper=periódico, document=documento, printed_page=página impresa, handwriting=letra a mano, pen=lapicero, material=material,
envelope=sobre, sticky_note=nota adhesiva, whiteboard=tablero, chalkboard=tablero, map=mapa, chart=gráfica, diagram=diagrama,
calendar=calendario, ticket=tiquete, receipt=recibo, money=dinero, currency=dinero, coin=moneda, credit_card=tarjeta de crédito,
passport=pasaporte, art=arte, painting=pintura cuadro, paintbrush=pincel brocha, easel=caballete, illustrations=ilustración,
graffiti=grafiti, origami=origami, stained_glass=vitral, flag=bandera, banner=pancarta, medal=medalla, trophy=trofeo,
tool=herramienta, hammer=martillo, screwdriver=destornillador, pliers=alicate, wrench=llave inglesa, scissors=tijeras,
power_saw=sierra, chainsaw=motosierra, axe=hacha, rope=cuerda, toolbox=caja de herramientas, measuring_tape=metro cinta métrica,
wood_processed=madera, wood_natural=madera tronco, toy=juguete, doll=muñeca, stuffed_animals=peluche, blocks=bloques,
puzzles=rompecabezas, ball=pelota balón, dice=dados, play_card=cartas naipes, board_game=juego de mesa, chess=ajedrez,
games=juegos, kite=cometa, swing_playground=columpio, slide_toy=rodadero, trampoline=trampolín, music=música,
musical_instrument=instrumento musical, guitar=guitarra, piano=piano, violin=violín, drum=tambor batería, flute=flauta,
trumpet=trompeta, saxophone=saxofón, accordion=acordeón, harp=arpa, tambourine=pandereta, ukulele=ukelele, concert=concierto,
orchestra=orquesta, performance=presentación show, dancing=baile, ballet=ballet, karaoke=karaoke, deejay=dj,
disco_ball=bola de discoteca, sport=deporte, recreation=recreación, workout=ejercicio, yoga=yoga, gymnastics=gimnasia,
health_club=gimnasio, dumbbell=mancuerna pesas, barbell=barra pesas, treadmill=trotadora, soccer=fútbol, basketball=baloncesto,
volleyball=voleibol, tennis=tenis deporte, baseball=béisbol, golf=golf, boxing=boxeo, martial_arts=artes marciales,
swimming=natación nadar, surfing=surf, diving=clavado, scuba=buceo, snorkeling=careteo, fishing=pesca, hiking=caminata,
rock_climbing=escalada, cycling=ciclismo, skateboard=patineta, skateboarding=patineta, rollerskates=patines, hunting=cacería,
equestrian=equitación, medicine=medicina, syringe=jeringa, thermometer=termómetro, stethoscope=estetoscopio,
cigarette=cigarrillo, cigar=tabaco, smoking_item=cigarrillo, conference=conferencia, underwater=bajo el agua, timepiece=reloj
""".replace("\n", " ").split(",") if "=" in p)

RUIDO = {"structure", "material", "conveyance", "portal"}      # salen casi siempre y no dicen nada
ACCIONES = {"cort"}         # «tabla de cortar» no prueba que alguien esté cortando

GRUPOS = [  # palabras que valen casi lo mismo
    "picar cortar trocear rebanar tajar partir", "tostada tostado bruschetta canape", "bol tazon cuenco", "sofa sillon mueble",
    "persona gente mujer hombre alguien", "cara rostro", "mano dedo", "carro auto coche vehiculo", "celular telefono movil",
    "comida alimento plato", "verdura vegetal hortaliza", "computador portatil laptop", "nina nino bebe", "fuego llama",
    "mar oceano playa", "bosque selva", "pasto cesped grama", "planta mata", "sonreir sonrie sonriendo sonriente reir rie riendo risa sonrisa", "caminar andar",
    "cocinar cocina preparar", "torta pastel", "jugo zumo", "papa patata", "dron aereo", "baile bailar danza",
    "mezclar revolver batir", "servir echar poner", "montana cerro colina", "casa hogar", "pared muro",
    "letrero aviso cartel", "pelo cabello", "abrazo abrazar", "hablar conversar charlar", "delantal mandil",
]
PISTAS = {  # si no hay coincidencia, lo que suele acompañarlo cuenta poquito (y varias pistas juntas, algo más)
    "picar": "cuchillo tabla mano", "tostada": "pan sandwich panaderia", "cebolla": "verdura", "tomate": "verdura", "ajo": "verdura",
    "zanahoria": "verdura", "lechuga": "ensalada verdura", "aguacate": "verdura fruta", "cilantro": "hierbas", "perejil": "hierbas",
    "cocinar": "cocina estufa olla sarten", "comer": "comida plato tenedor", "desayuno": "huevo pan cafe", "naturaleza": "arbol bosque planta",
    "persona": "cara mano ropa", "flor": "planta", "arbol": "planta vegetacion", "vino": "copa botella", "paisaje": "montana cielo exterior",
}


# ---------------------------------------------------------------- medir y partir en tomas
def _cuadros(ruta: Path, ancho: int, alto: int):
    """Cuadros BGR pequeños, uno a uno: un video de una hora no llena la memoria."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-hwaccel", "videotoolbox", "-i", str(ruta), "-map", "0:v:0", "-an",
                          "-vf", f"fps={FPS},scale={ancho}:{alto}:flags=area", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = ancho * alto * 3
    try:
        while len(b := p.stdout.read(n)) == n:
            yield np.frombuffer(b, np.uint8).reshape(alto, ancho, 3)
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def nitidez(gris: np.ndarray) -> float:
    """0-1: cuánto del contraste es detalle fino, en la parte más enfocada (el fondo puede estar borroso)."""
    g = gris.astype(np.float32)
    fino = (g - cv2.GaussianBlur(g, (0, 0), 1.2)) ** 2
    grueso = (g - cv2.GaussianBlur(g, (0, 0), 8)) ** 2
    t = (16, 9) if g.shape[1] >= g.shape[0] else (9, 16)
    f, c = (cv2.resize(x, t, interpolation=cv2.INTER_AREA) for x in (fino, grueso))
    r = np.sqrt(f / (c + 12))       # el 12 evita premiar el grano de una pared lisa
    return float(np.clip(np.sort(r.ravel())[-15:].mean(), 0, 1))


def medir(cuadros) -> dict[str, np.ndarray]:
    """Por cuadro: nitidez, luz, claros, velocidad de la cámara (anchos/s) y miniatura."""
    out = {k: [] for k in ("nitidez", "luz", "claros", "vel", "mini")}
    antes = ventana = None
    for im in cuadros:
        gris = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        e = 256 / max(gris.shape)
        g = cv2.resize(gris, None, fx=e, fy=e, interpolation=cv2.INTER_AREA).astype(np.float32)
        if ventana is None:
            ventana = cv2.createHanningWindow(g.shape[::-1], cv2.CV_32F)
        v = (0.0, 0.0)
        if antes is not None:
            (dx, dy), resp = cv2.phaseCorrelate(antes, g, ventana)
            if resp > 0.05:         # sin acuerdo no hay movimiento de cámara que medir
                v = (dx / 256 * FPS, dy / 256 * FPS)
        antes = g
        out["nitidez"].append(nitidez(gris)); out["luz"].append(gris.mean() / 255)
        out["claros"].append(np.percentile(g, 95) / 255); out["vel"].append(v)
        out["mini"].append(cv2.resize(im, (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32) / 255)
    return {k: np.array(v, np.float32) for k, v in out.items()}


def _media(x: np.ndarray, n: int) -> np.ndarray:
    n = min(n, len(x)) | 1
    if n > len(x):
        n = max(len(x) - 1, 1)
    p = np.pad(x, [(n // 2, n // 2)] + [(0, 0)] * (x.ndim - 1), mode="edge")
    s = np.cumsum(np.concatenate([np.zeros_like(p[:1]), p]), axis=0, dtype=np.float64)
    return (s[n:] - s[:-n]) / n


def _rachas(m: np.ndarray):
    b = np.flatnonzero(np.diff(np.r_[False, m, False].astype(int)))
    return list(zip(b[::2], b[1::2]))


def partir(m: dict[str, np.ndarray]) -> tuple[list[tuple[int, int]], list[tuple[int, int, str]]]:
    """(tomas, descartes) en índices de cuadro: separa cambios de escena y quita lo negro, movido o desenfocado."""
    n = len(m["luz"])
    if not n:
        return [], []
    vel = m["vel"]
    temblor = np.sqrt(_media(((vel - _media(vel, 5)) ** 2).sum(1), 7))
    malo = {"negro": (m["luz"] < 0.05) & (m["claros"] < 0.12),
            "movido": (temblor > 0.22) | (np.linalg.norm(_media(vel, 3), axis=1) > 0.9),
            "desenfocado": _media(m["nitidez"], 3) < max(0.09, 0.45 * np.percentile(m["nitidez"], 85))}
    mal, descartes = np.zeros(n, bool), []
    for motivo, x in malo.items():
        for a, b in _rachas(x & ~mal):
            if motivo == "negro" or b - a >= 0.4 * FPS:     # un tropiezo de un instante no daña la toma
                mal[a:b] = True
                descartes.append((int(a), int(b), motivo))
    d = np.r_[0, np.abs(np.diff(m["mini"], axis=0)).mean((1, 2, 3))] if n > 1 else np.zeros(1)
    cortes = [i for i in range(1, n) if d[i] > 0.09 and d[i] > 4 * np.median(d[max(i - 6, 1):i + 7])]
    tomas = []
    for a, b in _rachas(~mal):
        bordes = [a] + [c for c in cortes if a < c < b] + [b]
        for x, y in zip(bordes, bordes[1:]):
            tomas += _por_contenido(m["mini"], x, y)
    minimo = min(MIN_TOMA * FPS, n)
    descartes += [(int(a), int(b), "muy corta") for a, b in tomas if b - a < minimo]
    return [(int(a), int(b)) for a, b in tomas if b - a >= minimo], sorted(descartes)


def _por_contenido(mini: np.ndarray, a: int, b: int) -> list[tuple[int, int]]:
    """Una toma larga donde la cámara pasa de una cosa a otra se parte donde más cambia la imagen."""
    borde, w = int(2.5 * FPS), 2 * FPS
    if b - a < 8 * FPS:
        return [(a, b)]
    s = np.cumsum(np.concatenate([np.zeros_like(mini[:1]), mini[a:b]]), axis=0, dtype=np.float64)
    ks = np.arange(borde, b - a - borde + 1)
    dif = np.array([np.abs((s[min(k + w, b - a)] - s[k]) / min(w, b - a - k) - (s[k] - s[k - w]) / w).mean() for k in ks])
    k = int(ks[dif.argmax()])
    if dif.max() < 0.10:
        if b - a <= MAX_TOMA * FPS:
            return [(a, b)]
        k = (b - a) // 2
    return _por_contenido(mini, a, a + k) + _por_contenido(mini, a + k, b)


def movimiento(vel: np.ndarray) -> tuple[str, float]:
    """fijo, paneo o en mano, y la velocidad media en anchos de imagen por segundo."""
    if len(vel) < 2:
        return "fijo", 0.0
    v = vel[1:] if not vel[0].any() else vel
    rapidez = float(np.linalg.norm(v, axis=1).mean())
    neto = float(np.linalg.norm(v.mean(0)))
    tipo = "fijo" if rapidez < 0.012 else "paneo" if neto > 0.03 and neto > 0.65 * rapidez else "en mano"
    return tipo, round(rapidez, 3)


TONOS = [(8, "rojo"), (22, "naranja"), (34, "amarillo"), (85, "verde"), (100, "turquesa"), (128, "azul"), (150, "morado"),
         (170, "rosado"), (181, "rojo")]


def colores(im: np.ndarray, n: int = 4) -> list[dict]:
    """Colores que más se ven: [{nombre, hex, parte}]."""
    p = cv2.resize(im, (64, 64), interpolation=cv2.INTER_AREA)
    h, s, v = (c.ravel().astype(int) for c in cv2.split(cv2.cvtColor(p, cv2.COLOR_BGR2HSV)))
    nom = np.array([t for _, t in TONOS])[np.searchsorted([t for t, _ in TONOS], h, side="right").clip(0, len(TONOS) - 1)].astype("U10")
    nom[(h < 25) & (v < 165) & (s < 210)] = "café"
    nom[(h < 28) & (s < 90) & (v >= 165)] = "crema"
    nom[s < 38] = "gris"
    nom[(s < 38) & (v > 190)] = "blanco"
    nom[v < 45] = "negro"
    bgr, r = p.reshape(-1, 3), []
    for c in np.unique(nom):
        q = nom == c
        b, g, rj = np.median(bgr[q], axis=0).astype(int)
        r.append({"nombre": str(c), "hex": f"#{rj:02x}{g:02x}{b:02x}", "parte": round(float(q.mean()), 2)})
    return [x for x in sorted(r, key=lambda x: -x["parte"]) if x["parte"] >= 0.05][:n]


def _calidad(nit: float, luz: float, rapidez: float, tipo: str) -> float:
    exp = 1 - min(abs(luz - 0.45) / 0.45, 1) ** 2
    quieta = 1 - min(rapidez / (0.5 if tipo == "paneo" else 0.25), 1)
    return round(0.5 * min(nit / 0.45, 1) + 0.25 * exp + 0.25 * quieta, 3)


def _leer_uno(ruta: Path, programa: Path | None, tiras: Path, nombre: str) -> dict:
    """Mira un video y devuelve su ficha con las tomas; deja una tira de cuadros por toma en `tiras`."""
    info = exigir(ruta, audio=False)
    w, h = tamano(info["video"])
    e = min(LADO / max(w, h), 1)
    w, h = (max(int(round(x * e / 2)) * 2, 16) for x in (w, h))
    cada = FPS // 2 if info["duracion_s"] < 600 else 2 * FPS     # cada cuánto se guarda un cuadro para mirarlo
    with tempfile.TemporaryDirectory(prefix="hofman_tomas_") as tmp:
        tmp = Path(tmp)

        def guardar(cuadros):
            for i, im in enumerate(cuadros):
                if i % cada == 0:
                    cv2.imwrite(str(tmp / f"{i:07d}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
                yield im
        m = medir(guardar(_cuadros(ruta, w, h)))
        n = len(m["luz"])
        if not n:
            raise SystemExit(f"{ruta.name}: no pude sacar cuadros.")
        tramos, descartes = partir(m)
        hay = np.arange(0, n, cada)
        elegidos = []
        for a, b in tramos:
            dentro = hay[(hay >= a) & (hay < b)]
            if not len(dentro):
                dentro = hay[[np.abs(hay - (a + b) / 2).argmin()]]
            # en cada tercio, el cuadro más nítido
            tercio = np.minimum((dentro - a) * 3 // max(b - a, 1), 2)
            elegidos.append([int(max(dentro[tercio == k], key=lambda i: m["nitidez"][i])) for k in range(3) if (tercio == k).any()])
        foto = lambda i: tmp / f"{i:07d}.jpg"
        visto = _mirar([foto(i) for i in sorted({i for x in elegidos for i in x})], programa)
        tomas = []
        for k, ((a, b), ii) in enumerate(zip(tramos, elegidos), 1):
            ims = [cv2.imread(str(foto(i))) for i in ii]
            nit, luz = float(np.median(m["nitidez"][a:b])), float(m["luz"][a:b].mean())
            tipo, rapidez = movimiento(m["vel"][a:b])
            t = {"id": f"{nombre}_{k}", "desde": round(a / FPS, 3), "hasta": round(min(b / FPS, info["duracion_s"]), 3)}
            t |= {"dur": round(t["hasta"] - t["desde"], 3), "nitidez": round(nit, 3), "luz": round(luz, 3), "movimiento": tipo,
                  "rapidez": rapidez, "calidad": _calidad(nit, luz, rapidez, tipo), "colores": colores(np.hstack(ims)),
                  **_resumir([visto[str(foto(i))] for i in ii if str(foto(i)) in visto]), "descripcion": ""}
            tomas.append(t)
            alto = 200
            tira = np.hstack([cv2.resize(x, (int(x.shape[1] * alto / x.shape[0]), alto), interpolation=cv2.INTER_AREA) for x in ims])
            tiras.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(tiras / f"{t['id']}.jpg"), tira, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return {"dur": info["duracion_s"], "resolucion": info["video"]["resolucion"], "fps": info["video"]["fps"],
            "forma": "vertical" if h > w else "horizontal" if w > h else "cuadrado", "vision": bool(visto) or not tramos, "tomas": tomas,
            "descartes": [{"desde": round(a / FPS, 2), "hasta": round(b / FPS, 2), "motivo": q} for a, b, q in descartes]}


def _resumir(vistas: list[dict]) -> dict:
    """Junta lo que Vision vio en los cuadros de una toma. Lo que sale en todos pesa más que lo de uno solo."""
    if not vistas:
        return {"etiquetas": [], "caras": 0, "cara_max": 0.0, "manos": 0, "manos_media": 0.0, "texto": []}
    c = {}
    for v in vistas:
        for k, x in v["etiquetas"].items():
            if k not in RUIDO:
                c.setdefault(k, []).append(x)
    et = sorted(({"en": k, "es": ESPANOL.get(k, k.replace("_", " ")), "c": round((max(x) + sum(x) / len(vistas)) / 2, 2)}
                 for k, x in c.items()), key=lambda x: -x["c"])
    return {"etiquetas": [x for x in et if x["c"] >= 0.08][:30], "caras": max(len(v["caras"]) for v in vistas),
            "cara_max": round(max((q[3] for v in vistas for q in v["caras"]), default=0), 3),     # alto de la cara / alto del cuadro
            "manos": max(v["manos"] for v in vistas), "manos_media": round(sum(v["manos"] for v in vistas) / len(vistas), 2),
            "texto": list(dict.fromkeys(s for v in vistas for s in v["texto"] if len(s.strip()) > 2))[:12]}


# ---------------------------------------------------------------- la biblioteca en disco
def _archivo(biblioteca) -> Path:
    b = Path(biblioteca)
    return b if b.suffix == ".json" else b / "tomas.json"


def cargar(biblioteca) -> dict:
    r = _archivo(biblioteca)
    if not r.exists():
        raise SystemExit(f"No hay biblioteca en {r}. Primero: tomas leer CARPETA")
    return json.loads(r.read_text(encoding="utf-8"))


@contextlib.contextmanager
def _editar(biblioteca):
    """Abre la biblioteca con candado y la guarda de un golpe: leer y describir a la vez no se pisan."""
    r = _archivo(biblioteca)
    r.parent.mkdir(parents=True, exist_ok=True)
    with open(r.parent / f".{r.name}.lock", "w") as c:
        fcntl.flock(c, fcntl.LOCK_EX)
        d = json.loads(r.read_text(encoding="utf-8")) if r.exists() else {"version": VERSION, "carpetas": [], "videos": {}}
        yield d
        guardar_json(r, d)


def por_defecto(carpeta) -> Path:
    """salidas/biblioteca/<carpeta>/; si ese nombre ya es de otra carpeta (dos «fuente»), con una huella al final."""
    c = Path(carpeta).resolve()
    b = RAIZ / "salidas" / "biblioteca" / (c.name or "raiz")
    if _archivo(b).exists() and str(c) not in cargar(b)["carpetas"]:
        b = b.with_name(f"{b.name}_{hashlib.sha1(str(c).encode()).hexdigest()[:6]}")
    return b


def _listar(carpeta: Path, solo) -> list[Path]:
    out = []
    for d, sub, fs in os.walk(carpeta):
        sub[:] = sorted(x for x in sub if not x.startswith("."))
        out += [Path(d) / f for f in sorted(fs) if not f.startswith(".") and Path(f).suffix.lower() in VIDEOS
                and (not solo or any(fnmatch.fnmatch(f.lower(), s.lower()) or Path(f).stem.lower() == s.lower() for s in solo))]
    return out


def _nombre(ruta: Path, videos: dict) -> str:
    """Nombre corto para los ids; si dos celulares grabaron un IMG_0001, el segundo lleva huella."""
    base = re.sub(r"[^\w-]+", "-", ruta.stem) or "video"
    usados = {v.get("nombre") for k, v in videos.items() if k != str(ruta)}
    return base if base not in usados else f"{base}-{hashlib.sha1(str(ruta).encode()).hexdigest()[:5]}"


def _heredar(ficha: dict, vieja: dict | None):
    """Una descripción escrita a mano no se pierde al releer el mismo video."""
    if not vieja or vieja.get("firma") != ficha["firma"]:
        return
    for t in ficha["tomas"]:
        for v in vieja["tomas"]:
            comun = min(t["hasta"], v["hasta"]) - max(t["desde"], v["desde"])
            if v["descripcion"] and comun > 0.6 * max(t["dur"], v["dur"]):
                t["descripcion"] = v["descripcion"]


def leer(carpeta, biblioteca=None, solo: list[str] | None = None, de_nuevo: bool = False, aviso=print) -> dict:
    """Lee los videos nuevos o cambiados de la carpeta. `solo`: nombres o patrones (IMG_19*). Guarda video por video:
    si se interrumpe, sigue donde iba. Devuelve {biblioteca, nuevos, iguales, errores, hojas, tomas}."""
    carpeta = Path(carpeta).expanduser().resolve()
    if not carpeta.is_dir():
        raise SystemExit(f"No encuentro la carpeta: {carpeta}")
    biblioteca = _archivo(biblioteca or por_defecto(carpeta)).parent
    rutas = _listar(carpeta, solo)
    programa, buscado = None, False

    def vision():
        nonlocal programa, buscado
        if not buscado:
            programa, buscado = ayudante(), True
            if not programa:
                aviso("Sin Vision (falta swiftc o no compiló): anoto medidas y colores; lo que se ve lo describe Claude con las hojas.")
        return programa
    nuevos, iguales, errores = [], 0, []
    with _editar(biblioteca) as d:
        if str(carpeta) not in d["carpetas"]:
            d["carpetas"].append(str(carpeta))
    for i, ruta in enumerate(rutas, 1):
        try:
            s = ruta.stat()
        except OSError:
            errores.append(f"{ruta.name}: no está (¿disco desconectado?)")
            continue
        marca, videos = [s.st_size, s.st_mtime_ns], cargar(biblioteca)["videos"]
        vieja = videos.get(str(ruta))
        # Al día: misma versión y ya mirado con Vision (o sin él, si este Mac no lo tiene)
        al_dia = lambda v: v and not de_nuevo and v["version"] == VERSION and (v["vision"] or not vision())
        if al_dia(vieja) and vieja["marca"] == marca:
            iguales += 1
            continue
        try:
            huella = firma(ruta)
            # El mismo video, movido o con otra fecha: no se vuelve a mirar
            antes = str(ruta) if vieja and vieja["firma"] == huella else next(
                (k for k, v in videos.items() if v["firma"] == huella and not os.path.exists(k)), None)
            if antes and al_dia(videos[antes]):
                with _editar(biblioteca) as d:
                    d["videos"][str(ruta)] = d["videos"].pop(antes) | {"marca": marca}
                iguales += 1
                continue
            nombre = _nombre(ruta, videos)
            ficha = _leer_uno(ruta, vision(), biblioteca / "cuadros", nombre) | {
                "nombre": nombre, "marca": marca, "firma": huella, "version": VERSION}
        except (SystemExit, OSError, subprocess.SubprocessError, cv2.error) as e:
            errores.append(f"{ruta.name}: {e}")
            continue
        with _editar(biblioteca) as d:
            vieja = d["videos"].get(str(ruta))
            _heredar(ficha, vieja)
            d["videos"][str(ruta)] = ficha
        for t in (vieja or {}).get("tomas", [])[len(ficha["tomas"]):]:
            (biblioteca / "cuadros" / f"{t['id']}.jpg").unlink(missing_ok=True)
        nuevos.append(ruta.name)
        aviso(f"[{i}/{len(rutas)}] {ruta.name}: {len(ficha['tomas'])} tomas")
    return {"biblioteca": str(biblioteca), "nuevos": nuevos, "iguales": iguales, "errores": errores, "hojas": _hojas(biblioteca),
            "tomas": len(tomas(biblioteca))}


def tomas(biblioteca, sin_describir: bool = False) -> list[dict]:
    """Todas las tomas, cada una con su archivo."""
    return [t | {"archivo": k, "forma": v["forma"]} for k, v in cargar(biblioteca)["videos"].items() for t in v["tomas"]
            if not (sin_describir and t["descripcion"])]


def hoja(biblioteca, ts: list[dict], salida: Path) -> Path:
    """Hoja de contacto: una tira de cuadros por toma con su id, duración y movimiento."""
    ancho, celdas = 1000, []
    for t in ts:
        im = cv2.imread(str(_archivo(biblioteca).parent / "cuadros" / f"{t['id']}.jpg"))
        c = np.full((226, ancho, 3), 24, np.uint8)
        if im is not None:
            e = min(ancho / im.shape[1], 1)
            im = cv2.resize(im, None, fx=e, fy=e, interpolation=cv2.INTER_AREA)[:200]
            c[26:26 + im.shape[0], :im.shape[1]] = im
        cv2.putText(c, f"{t['id']}   {t['desde']:.1f}-{t['hasta']:.1f} s   {t['movimiento']}", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (235, 235, 235), 1, cv2.LINE_AA)
        celdas.append(c)
    if len(celdas) % 2:
        celdas.append(np.full((226, ancho, 3), 24, np.uint8))
    im = np.vstack([np.hstack([a, np.full((226, 10, 3), 24, np.uint8), b]) for a, b in zip(celdas[::2], celdas[1::2])])
    tmp = Path(salida).with_name(f".{os.getpid()}_{Path(salida).name}")
    cv2.imwrite(str(tmp), im, [cv2.IMWRITE_JPEG_QUALITY, 85])
    os.replace(tmp, salida)
    return Path(salida)


def _hojas(biblioteca: Path, por_hoja: int = 16) -> list[str]:
    """Hojas de las tomas que todavía no salen en ninguna."""
    faltan = [t for t in tomas(biblioteca) if not t.get("hoja")]
    n = max([int(p.stem.split("_")[1]) for p in biblioteca.glob("hoja_[0-9]*.jpg")], default=0)
    hechas, donde = [], {}
    for i in range(0, len(faltan), por_hoja):
        n += 1
        p = hoja(biblioteca, faltan[i:i + por_hoja], biblioteca / f"hoja_{n:03d}.jpg")
        hechas.append(str(p))
        donde |= {t["id"]: p.name for t in faltan[i:i + por_hoja]}
    if donde:
        with _editar(biblioteca) as d:
            for v in d["videos"].values():
                for t in v["tomas"]:
                    if t["id"] in donde:
                        t["hoja"] = donde[t["id"]]
    return hechas


def describir(biblioteca, textos: dict[str, str]) -> dict:
    """Guarda lo que se ve de verdad en cada toma. Un texto vacío borra la descripción."""
    cargar(biblioteca)      # que exista
    faltan = dict(textos)
    with _editar(biblioteca) as d:
        for v in d["videos"].values():
            for t in v["tomas"]:
                if t["id"] in faltan:
                    t["descripcion"] = " ".join(str(faltan.pop(t["id"])).split())
    return {"guardadas": len(textos) - len(faltan), "desconocidas": sorted(faltan)}


# ---------------------------------------------------------------- buscar
VACIAS = set("a al ante con de del desde el en entre es esta este la las lo los mas mi muy o para por que se sin sobre su sus "
             "toma tomas un una unas unos video y ya donde".split())
FINALES = ("iendo", "ando", "endo", "adas", "ados", "idas", "idos", "ada", "ado", "ida", "ido", "aba", "ia", "ar", "er", "ir", "an", "en")


def raiz(p: str) -> str:
    """Raíz aproximada: manos→man, tomates→tomat, picando/picar/pica→pic."""
    p = "".join(c for c in unicodedata.normalize("NFD", p.lower()) if unicodedata.category(c) != "Mn")
    if len(p) > 4 and p.endswith("ces"):
        p = p[:-3] + "z"
    elif len(p) > 3 and p.endswith("s"):
        p = p[:-1]
    for f in FINALES:
        if p.endswith(f) and len(p) - len(f) >= 3:
            p = p[:-len(f)]
            break
    else:
        if len(p) > 3 and p[-1] in "aeio":
            p = p[:-1]
    return p[:-2] + "c" if len(p) > 3 and p.endswith("qu") else p


def palabras(texto: str) -> list[str]:
    limpio = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return list(dict.fromkeys(raiz(p) for p in re.findall(r"[a-z0-9]+", limpio) if p not in VACIAS))


def _parecidas() -> dict[str, dict[str, float]]:
    r = {}
    for g in GRUPOS:
        ps = palabras(g)
        for a in ps:
            r.setdefault(a, {}).update({b: 0.7 for b in ps if b != a})
    for a, b in PISTAS.items():
        for x in palabras(a):
            for y in [x] + [k for k, f in r.get(x, {}).items() if f == 0.7]:
                for z in palabras(b):
                    r.setdefault(y, {}).setdefault(z, 0.25)
    return r


PARECIDAS = _parecidas()


def _campos(t: dict) -> dict[str, tuple[float, str]]:
    """{raíz: (peso, de dónde sale)} de todo lo que se sabe de una toma."""
    r = {}

    def anota(texto, peso, origen):
        for p in palabras(texto):
            if peso > r.get(p, (0,))[0]:
                r[p] = (peso, origen)
    auto = 0.5 if t["descripcion"] else 1.0     # si alguien ya la miró, lo automático pesa menos
    anota(t["descripcion"], 3.0, "descripción")
    for e in t["etiquetas"]:
        anota(" ".join(p for p in e["es"].split() if raiz(p) not in ACCIONES), auto * (0.3 + 0.9 * e["c"]), "etiqueta")
        anota(e["en"].replace("_", " "), auto * (0.3 + 0.9 * e["c"]), "etiqueta")
    if t["caras"]:
        anota("cara persona" + (" primer plano" if t["cara_max"] > 0.35 else ""), auto, "caras")
    if t["manos"]:
        anota("mano", auto * (0.4 + 0.3 * min(t["manos_media"], 2)), "manos")
    anota(" ".join(t["texto"]), 0.8, "texto en la imagen")
    anota(f"{t['movimiento'].replace('en mano', 'movida')} {t['forma']}", 0.6, "cámara")      # «en mano» no es una mano
    for c in t["colores"]:
        anota(c["nombre"], 0.3 + 0.5 * c["parte"], "color")
    anota(re.sub(r"[_\W]+", " ", Path(t["archivo"]).stem), 0.8, "nombre del archivo")
    return r


def buscar(biblioteca, consulta: str, n: int = 10, min_s: float = 0) -> list[dict]:
    """Las tomas que mejor responden, con `puntos` (0-1, por palabra encontrada) y `por` (en qué se basó cada palabra).
    `seguro` es False si alguna palabra no apareció tal cual o por sinónimo: es la más cercana, hay que mirarla."""
    ts = [t for t in tomas(biblioteca) if t["dur"] >= min_s]
    qs = palabras(consulta)
    if not qs or not ts:
        return []
    campos = [_campos(t) for t in ts]
    # Una palabra que está en todas las tomas distingue poco
    peso = {q: 0.5 + math.log(1 + len(ts) / (1 + sum(q in c for c in campos))) for q in qs}
    r = []
    for t, c in zip(ts, campos):
        total, por, seguro = 0.0, {}, True
        for q in qs:
            cerca = PARECIDAS.get(q, {})
            ops = [(c[q][0], q)] if q in c else []
            ops += [(c[s][0] * f, s) for s, f in cerca.items() if s in c and f > 0.5]
            pistas = {s: c[s][0] * f for s, f in cerca.items() if s in c and f <= 0.5}
            v, s = max(ops, default=(0, None))
            if s and v >= sum(pistas.values()):
                por[q] = c[s][1] + ("" if s == q else f" (parecido: {s})")
            else:
                seguro &= bool(s)
                v = max(v, min(sum(pistas.values()), 0.7))
                if pistas:
                    por[q] = f"pistas: {', '.join(pistas)}"
            total += peso[q] * v
        if total:
            r.append(t | {"puntos": round(total / (3 * sum(peso.values())), 3), "seguro": seguro, "por": por})
    r.sort(key=lambda t: (-round(t["puntos"], 2), -t["calidad"]))
    return [t | {"disponible": os.path.exists(t["archivo"])} for t in r[:n]]
