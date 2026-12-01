"""The ingredients the built-in dishes are made of (Madplan 0.6.0).

One line per ingredient:  key | name | shop group | grams per piece | Frida hint

- key: what dishes.py uses ("hakket_okse 500").
- shop group: where it is in the shop - the shopping list is grouped by it.
- grams per piece: 0 when it is bought by weight; otherwise the shopping list
  also says "≈ 3 stk".
- Frida hint: words in the food's name in DTU's food composition database
  (Frida). After the administrator imports Frida, each ingredient is matched
  to the Frida food whose name fits these words best; a wrong match is fixed
  by hand in the admin app. Nothing here holds nutrient values - they come
  from Frida only.

Amounts in the dishes are grams (or ml for liquids, taken as grams).
"""
from __future__ import annotations

SHOP_GROUPS = ["Frugt & grønt", "Kød & fisk", "Mejeri & æg", "Brød & bageri", "Kolonial",
               "Frost", "Konserves", "Krydderier & sovse"]

_RAW = """
hakket_okse | Hakket oksekød 8-12 % | Kød & fisk | 0 | oksekød hakket 8-12 rå
hakket_svinekalv | Hakket svine- og kalvekød | Kød & fisk | 0 | svine kalvekød hakket rå
hakket_svin | Hakket svinekød | Kød & fisk | 0 | svinekød hakket rå
hakket_kylling | Hakket kyllingekød | Kød & fisk | 0 | kylling hakket rå
oksesteg | Oksesteg (culotte/tyksteg) | Kød & fisk | 0 | oksekød culotte rå
oksebryst | Oksebryst | Kød & fisk | 0 | oksekød bryst rå
oksegullasch | Oksekød i tern (gullasch) | Kød & fisk | 0 | oksekød bov rå
bøf | Oksebøf (mørbrad/entrecote) | Kød & fisk | 0 | oksekød entrecote rå
flæskesteg | Flæskesteg (svinekam med svær) | Kød & fisk | 0 | svinekød kam med svær rå
svinekam | Svinekam uden svær | Kød & fisk | 0 | svinekød kam rå
koteletter | Svinekoteletter | Kød & fisk | 0 | svinekød kotelet rå
mørbrad | Svinemørbrad | Kød & fisk | 0 | svinekød mørbrad rå
stegeflæsk | Stegeflæsk i skiver | Kød & fisk | 0 | svinekød brystflæsk rå
bacon | Bacon i skiver | Kød & fisk | 0 | bacon
skinke | Kogt skinke (pålæg) | Kød & fisk | 0 | skinke kogt
hamburgerryg | Hamburgerryg | Kød & fisk | 0 | hamburgerryg
medister | Medisterpølse | Kød & fisk | 0 | medisterpølse rå
pølser | Wienerpølser | Kød & fisk | 50 | pølse wiener
spegepølse | Spegepølse | Kød & fisk | 0 | spegepølse
lammekølle | Lammekølle | Kød & fisk | 0 | lammekød kølle rå
kylling_hel | Hel kylling | Kød & fisk | 1400 | kylling hel rå
kyllingebryst | Kyllingebryst | Kød & fisk | 150 | kylling brystfilet rå
kyllingelår | Kyllingeoverlår | Kød & fisk | 120 | kylling lår rå
andebryst | Andebryst | Kød & fisk | 300 | and bryst rå
and | Hel and | Kød & fisk | 2500 | and hel rå
kalkun | Kalkunbryst | Kød & fisk | 0 | kalkun bryst rå
torsk | Torskefilet | Kød & fisk | 0 | torsk filet rå
laks | Laksefilet | Kød & fisk | 0 | laks opdræt rå
rødspætte | Rødspættefilet | Kød & fisk | 0 | rødspætte rå
sej | Sejfilet | Kød & fisk | 0 | sej rå
fiskefars | Fiskefars | Kød & fisk | 0 | fiskefars
rejer | Rejer, pillede | Kød & fisk | 0 | rejer kogte
tun | Tun i vand (dåse) | Konserves | 0 | tun i vand konserves
sild | Marinerede sild | Konserves | 0 | sild marineret
makrel | Makrel i tomat (dåse) | Konserves | 0 | makrel tomat konserves
røget_laks | Røget laks | Kød & fisk | 0 | laks røget
muslinger | Blåmuslinger | Kød & fisk | 0 | blåmuslinger rå
kartofler | Kartofler | Frugt & grønt | 100 | kartofler rå
nye_kartofler | Nye kartofler | Frugt & grønt | 40 | kartofler nye rå
søde_kartofler | Søde kartofler | Frugt & grønt | 300 | sød kartoffel rå
løg | Løg | Frugt & grønt | 100 | løg rå
rødløg | Rødløg | Frugt & grønt | 100 | rødløg rå
porre | Porre | Frugt & grønt | 200 | porre rå
hvidløg | Hvidløg | Frugt & grønt | 5 | hvidløg rå
gulerødder | Gulerødder | Frugt & grønt | 80 | gulerod rå
pastinak | Pastinak | Frugt & grønt | 150 | pastinak rå
persillerod | Persillerod | Frugt & grønt | 100 | persillerod rå
knoldselleri | Knoldselleri | Frugt & grønt | 600 | selleri knold rå
bladselleri | Bladselleri | Frugt & grønt | 40 | bladselleri rå
rødbeder | Rødbeder | Frugt & grønt | 150 | rødbede rå
kål_hvid | Hvidkål | Frugt & grønt | 1000 | hvidkål rå
kål_rød | Rødkål, frisk | Frugt & grønt | 1000 | rødkål rå
rødkål_glas | Rødkål (glas) | Konserves | 0 | rødkål syltet
grønkål | Grønkål | Frugt & grønt | 0 | grønkål rå
spidskål | Spidskål | Frugt & grønt | 700 | spidskål rå
rosenkål | Rosenkål | Frugt & grønt | 0 | rosenkål rå
blomkål | Blomkål | Frugt & grønt | 600 | blomkål rå
broccoli | Broccoli | Frugt & grønt | 400 | broccoli rå
squash | Squash | Frugt & grønt | 300 | squash rå
aubergine | Aubergine | Frugt & grønt | 300 | aubergine rå
peberfrugt | Peberfrugt | Frugt & grønt | 150 | peberfrugt rød rå
tomater | Tomater | Frugt & grønt | 100 | tomat rå
cherrytomater | Cherrytomater | Frugt & grønt | 0 | tomat cherry rå
agurk | Agurk | Frugt & grønt | 350 | agurk rå
salat | Salat (hoved) | Frugt & grønt | 300 | salat hoved rå
spinat | Spinat | Frugt & grønt | 0 | spinat rå
champignon | Champignon | Frugt & grønt | 0 | champignon rå
majs | Majs (dåse) | Konserves | 0 | majs konserves
ærter | Ærter, frosne | Frost | 0 | ærter frosne
grønne_bønner | Grønne bønner | Frost | 0 | bønner grønne frosne
ærter_gule | Gule flækærter | Kolonial | 0 | ærter gule tørrede
kikærter | Kikærter (dåse) | Konserves | 0 | kikærter kogte
kidneybønner | Kidneybønner (dåse) | Konserves | 0 | kidneybønner kogte
linser | Røde linser | Kolonial | 0 | linser røde tørrede
hakkede_tomater | Hakkede tomater (dåse) | Konserves | 400 | tomat konserves hakket
tomatpuré | Tomatpuré | Konserves | 0 | tomatpuré
kokosmælk | Kokosmælk | Konserves | 400 | kokosmælk
asier | Asier | Konserves | 0 | asier
agurkesalat | Agurkesalat | Konserves | 0 | agurkesalat
rødbeder_syltede | Syltede rødbeder | Konserves | 0 | rødbede syltet
syltetøj | Ribsgelé/syltetøj | Konserves | 0 | syltetøj
æbler | Æbler | Frugt & grønt | 150 | æble rå
citron | Citron | Frugt & grønt | 100 | citron rå
appelsin | Appelsin | Frugt & grønt | 200 | appelsin rå
bananer | Bananer | Frugt & grønt | 120 | banan rå
avocado | Avocado | Frugt & grønt | 150 | avocado rå
svesker | Svesker | Kolonial | 0 | svesker tørrede
persille | Persille | Frugt & grønt | 0 | persille rå
dild | Dild | Frugt & grønt | 0 | dild rå
purløg | Purløg | Frugt & grønt | 0 | purløg rå
basilikum | Basilikum | Frugt & grønt | 0 | basilikum frisk
koriander | Koriander, frisk | Frugt & grønt | 0 | koriander frisk
ingefær | Ingefær | Frugt & grønt | 0 | ingefær rå
chili | Chili, frisk | Frugt & grønt | 0 | chili rå
æg | Æg | Mejeri & æg | 55 | æg høne hele rå
mælk | Letmælk | Mejeri & æg | 0 | mælk letmælk
fløde | Piskefløde | Mejeri & æg | 0 | fløde piskefløde 38
madlavningsfløde | Madlavningsfløde 9 % | Mejeri & æg | 0 | fløde madlavning
creme_fraiche | Creme fraiche 18 % | Mejeri & æg | 0 | creme fraiche 18
skyr | Skyr / græsk yoghurt | Mejeri & æg | 0 | yoghurt græsk
smør | Smør | Mejeri & æg | 0 | smør saltet
ost | Revet ost (mozzarella/cheddar) | Mejeri & æg | 0 | ost mozzarella
ost_skiver | Skiveost 30+ | Mejeri & æg | 0 | ost skiveost 30+
parmesan | Parmesan | Mejeri & æg | 0 | parmesan
feta | Feta | Mejeri & æg | 0 | feta ost
flødeost | Flødeost | Mejeri & æg | 0 | flødeost
remoulade | Remoulade | Krydderier & sovse | 0 | remoulade
mayonnaise | Mayonnaise | Krydderier & sovse | 0 | mayonnaise
ketchup | Ketchup | Krydderier & sovse | 0 | ketchup
sennep | Sennep | Krydderier & sovse | 0 | sennep
sojasovs | Sojasovs | Krydderier & sovse | 0 | sojasauce
sovsekulør | Brun sovs (jævning, bouillon) | Krydderier & sovse | 0 | sovs brun
bouillon | Bouillon | Krydderier & sovse | 0 | bouillon
karry | Karry | Krydderier & sovse | 0 | karry pulver
taco_krydderi | Taco-krydderi | Krydderier & sovse | 0 | taco krydderi
pesto | Pesto | Krydderier & sovse | 0 | pesto grøn
olie | Olie | Kolonial | 0 | rapsolie
mel | Hvedemel | Kolonial | 0 | hvedemel
rasp | Rasp | Kolonial | 0 | rasp
sukker | Sukker | Kolonial | 0 | sukker hvidt
havregryn | Havregryn | Kolonial | 0 | havregryn
ris | Ris | Kolonial | 0 | ris hvide rå
risengrød_ris | Grødris | Kolonial | 0 | ris grødris rå
spaghetti | Spaghetti | Kolonial | 0 | spaghetti tørret
pasta | Pasta (penne, skruer) | Kolonial | 0 | pasta tørret
lasagneplader | Lasagneplader | Kolonial | 0 | lasagne plader tørrede
nudler | Nudler | Kolonial | 0 | nudler æg tørrede
couscous | Couscous / bulgur | Kolonial | 0 | couscous tørret
tortillas | Tortillas | Brød & bageri | 40 | tortilla hvede
tacoskaller | Tacoskaller | Kolonial | 12 | taco skal majs
rugbrød | Rugbrød | Brød & bageri | 0 | rugbrød
franskbrød | Franskbrød | Brød & bageri | 0 | franskbrød
burgerboller | Burgerboller | Brød & bageri | 60 | bolle hvede
pølsebrød | Pølsebrød | Brød & bageri | 40 | pølsebrød
pizzadej | Pizzadej | Brød & bageri | 0 | pizzadej
butterdej | Butterdej | Frost | 0 | butterdej
pommes_frites | Pommes frites (frost) | Frost | 0 | pommes frites frost
fiskefrikadeller | Fiskefrikadeller (færdige) | Kød & fisk | 0 | fiskefrikadeller
fiskefilet_pane | Panerede fiskefileter (frost) | Frost | 0 | fisk paneret frost
kartoffelmos_pulver | Kartoffelmospulver | Kolonial | 0 | kartoffelmos pulver
tomatsuppe | Tomatsuppe base (passata) | Konserves | 0 | tomat passata
tofu | Tofu | Mejeri & æg | 0 | tofu
mandler | Mandler | Kolonial | 0 | mandler
rosiner | Rosiner | Kolonial | 0 | rosiner
kanel | Kanel | Krydderier & sovse | 0 | kanel
"""

INGREDIENTS: dict[str, dict] = {}
for _line in _RAW.strip().splitlines():
    _key, _name, _group, _piece, _hint = (x.strip() for x in _line.split("|"))
    assert _group in SHOP_GROUPS, _line
    INGREDIENTS[_key] = {"key": _key, "name": _name, "group": _group, "piece": int(_piece), "hint": _hint}
