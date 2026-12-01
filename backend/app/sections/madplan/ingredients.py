"""Madplan's ingredients (0.6.0; rewritten 0.7.0).

One line per ingredient:

    key | name | shop group | grams per piece | Frida food | other names

- key: what dishes.py uses ("hakket_okse 500"). Never changed once released.
- shop group: where it is in the shop (FG frugt & grønt, KF kød & fisk,
  ME mejeri & æg, BB brød & bageri, KO kolonial, FR frost, KS konserves,
  KR krydderier & sovse) - the shopping list is grouped by it.
- grams per piece: 0 when it is bought by weight; otherwise the shopping list
  also says "≈ 3 stk", and "2 løg" in a recipe becomes 200 g.
- Frida food: the food's exact name in DTU's Danish food composition
  database (Den Danske Fødevaredatabase, fcdb.fooddata.dk, version 6.1 -
  CC BY 4.0, DTU Fødevareinstituttet). "-" when Frida has nothing of the
  kind; then the ingredient does not count in a dish's nutrition, and the
  dish says so. 0.6.x matched by loose hint words, and on the real database
  kartofler became "Kartoffel, chips" and mælk "Mælkebøtte, blade" - so each
  ingredient now names its food. A few have no food of their own and name
  the nearest of the same kind (tortillas: pitabrød; pizzadej: hvedebrød;
  butterdej: croissant; rødløg: løg). Only the names are here - the numbers
  come from the administrator's own import of Frida.
- other names: what recipes call it ("oksefars", "kyllingefilet", "rød
  peberfrugt"), for the recipe import. An ingredient is matched on a whole
  name only - "sødmælk" is not "mælk" (0.6.5 made a recipe's sødmælk into
  Letmælk). The ingredient's own name always counts.

Amounts in the dishes are grams (or ml for liquids, taken as grams).
"""
from __future__ import annotations

from .words import key as _key

SHOP_GROUPS = ["Frugt & grønt", "Kød & fisk", "Mejeri & æg", "Brød & bageri", "Kolonial",
               "Frost", "Konserves", "Krydderier & sovse"]
_CODES = dict(zip(("FG", "KF", "ME", "BB", "KO", "FR", "KS", "KR"), SHOP_GROUPS))

_RAW = """
hakket_okse | Hakket oksekød 8-12 % | KF | 0 | Oksekød, hakket, 8-12% fedt, rå | hakket oksekød, oksefars, hakket okse
hakket_svinekalv | Hakket svine- og kalvekød | KF | 0 | Kalv- og svinekød, hakket kalv og flæsk, 15-20% fedt, råt | hakket kalv og flæsk, hakket kalve og svinekød, hakket kalv og svin, hakket svin og kalv, kalv og flæsk, blandet fars, fars, hakket blandet kød
hakket_svin | Hakket svinekød | KF | 0 | Grisekød, hakket, 10-15% fedt, råt | hakket grisekød, hakket svin, hakket gris, svinefars, hakket flæsk
hakket_kylling | Hakket kyllingekød | KF | 0 | Kyllingekød, hakket, 3-10% fedt, rå | hakket kylling, kyllingefars
oksesteg | Oksesteg (culotte/tyksteg) | KF | 0 | Oksekød, tykstegsfilet med kappe, rå | oksesteg, culotte, cuvette, tyksteg, tykstegsfilet, roastbeef
oksebryst | Oksebryst | KF | 0 | Oksekød, bryst, rå | spidsbryst, tykbryst
oksegullasch | Oksekød i tern (gullasch) | KF | 0 | Oksekød, tykbov (marvpibebov), rå | oksekød i tern, gullasch, gullaschkød, grydekød, oksegrydekød, okseklump, oksebov, oksehøjreb, højreb, oksekød, oksekød i strimler, oksestrimler
bøf | Oksebøf (mørbrad/entrecote) | KF | 0 | Oksekød, filet, marmoreret, rå | oksebøf, bøf, bøffer, oksebøffer, entrecote, entrecotes, oksemørbrad, ribeye, oksefilet
flæskesteg | Flæskesteg (svinekam med svær) | KF | 0 | Grisekød, mellemkam med svær, rå | flæskesteg, svinekam med svær, ribbensteg, ribbenssteg, kamsteg
svinekam | Svinekam uden svær | KF | 0 | Grisekød, kam uden svær, ca. 3 mm spæk, rå | svinekam, kamsteg uden svær
koteletter | Svinekoteletter | KF | 150 | Grisekød, kam uden svær, ca. 3 mm spæk, rå | koteletter, kotelet, svinekotelet
nakkefilet | Nakkefilet / nakkekoteletter | KF | 0 | Grisekød, nakkefilet, helt afpudset (Nakkekotelet), rå | nakkefilet, nakkekoteletter, nakkekotelet, svinenakke, nakkekam
svinekød_tern | Svinekød i tern (skinkekød) | KF | 0 | Grisekød, skinkeklump, helt afpudset, rå | svinekød i tern, svinekød, grisekød, skinkekød, skinkekød i tern, skinkekød i strimler, svinekød i strimler, svinestrimler
skinkeschnitzel | Skinkeschnitzler | KF | 120 | Grisekød, skinke af inderlår, helt afpudset, rå | skinkeschnitzel, svineschnitzler, schnitzler, schnitzel
mørbrad | Svinemørbrad | KF | 0 | Grisekød, mørbrad, afpudset, rå | mørbrad, svinemørbrader, mørbrader
stegeflæsk | Stegeflæsk i skiver | KF | 0 | Grisekød, bryst med svær, rå | stegeflæsk, flæsk i skiver, flæsk, brystflæsk, svinebryst, stegt flæsk
bacon | Bacon i skiver | KF | 0 | Bacon i skiver, rå | bacon, baconskiver, røget bacon, bacon i tern, bacontern, baconstrimler, bacon i strimler
skinke | Kogt skinke (pålæg) | KF | 0 | Skinke, kogt, skiveskåret | kogt skinke, skinke, skinke i tern, skinketern, skinkestrimler, skinke i strimler, sandwichskinke, toastskinke
lufttørret_skinke | Lufttørret skinke (parma/serrano) | KF | 0 | Tørret skinke, Serrano | lufttørret skinke, parmaskinke, serranoskinke, prosciutto, serrano skinke, parma skinke
hamburgerryg | Hamburgerryg | KF | 0 | Hamburgerryg, røget |
medister | Medisterpølse | KF | 0 | Medisterpølse, rå | medister
pølser | Wienerpølser | KF | 50 | Wienerpølse | pølser, wienerpølse, røde pølser, hotdogpølser, grillpølser, cocktailpølser
spegepølse | Spegepølse | KF | 0 | Spegepølse | salami
leverpostej | Leverpostej | KF | 0 | Leverpostej |
lammekølle | Lammekølle | KF | 0 | Lammekød, kølle, uspec., rå | lammekød, lammesteg
kylling_hel | Hel kylling | KF | 1400 | Kylling, kød og skind, rå | høne, suppehøne, stegekylling
kyllingebryst | Kyllingebryst | KF | 150 | Kylling, kød, rå | kyllingebrystfilet, kyllingefilet, kyllingeinderfilet, kylling, kyllingekød, kyllingestrimler, kylling i strimler, kyllingebryst uden skind, kyllingebrystfileter, kyllingefileter, kyllingeinderfileter
kyllingelår | Kyllingeoverlår | KF | 120 | Kylling, lår, kød og skind, rå | kyllingelår, kyllingeunderlår, overlår, udbenede kyllingelår, udbenede kyllingeoverlår, kyllingelårfilet, kyllingelårfileter, kyllingeoverlårsfilet
andebryst | Andebryst | KF | 300 | And, kød og skind, rå |
and | Hel and | KF | 2500 | And, kød og skind, rå | and, andesteg
kalkun | Kalkunbryst | KF | 0 | Kalkun, kød, rå | kalkun, kalkunkød, kalkunbrystfilet, kalkunfilet, kalkunstrimler
torsk | Torskefilet | KF | 0 | Torsk, filet, rå | torsk, torskeloin, torskeryg, torskefileter
laks | Laksefilet | KF | 0 | Laks, atlantisk, opdræt, rå | laks, laksefileter, lakseside, laksestykker, fersk laks
ørred | Ørred | KF | 0 | Ørred, regnbue-, rå | ørredfilet, ørredfileter
rødspætte | Rødspættefilet | KF | 0 | Rødspætte, rå | rødspætte, rødspættefileter, rødspætter
sej | Sejfilet | KF | 0 | Mørksej, rå | sej, sejfileter
fiskefars | Fiskefars | KF | 0 | Fiskefars, rå |
rejer | Rejer, pillede | KF | 0 | Reje, dybvands-, kogt, dybfrost | rejer, pillede rejer, kogte rejer, koldtvandsrejer, grønlandske rejer, rejer i lage
tigerrejer | Tigerrejer (rå) | FR | 0 | Tigerreje, opdræt, rå, dybfrost | tigerrejer, rå rejer, kæmperejer, rå tigerrejer, scampi
tun | Tun i vand (dåse) | KS | 0 | Tun i vand, konserves | tun i vand, tun, tun på dåse, dåsetun, tun i olie
sild | Marinerede sild | KS | 0 | Sild, marineret | sild, marineret sild, hvide sild
makrel | Makrel i tomat (dåse) | KS | 0 | Makrel i tomat, konserves | makrel i tomat
røget_laks | Røget laks | KF | 0 | Laks, atlantisk, opdræt, koldrøget | koldrøget laks, røgelaks
muslinger | Blåmuslinger | KF | 0 | Musling, rå | muslinger
kartofler | Kartofler | FG | 100 | Kartoffel, uspec., rå | kartoffel, bagekartofler, bagekartoffel, melede kartofler, faste kartofler
nye_kartofler | Nye kartofler | FG | 40 | Kartoffel, ny (maj til september), rå | ny kartoffel, aspargeskartofler
søde_kartofler | Søde kartofler | FG | 300 | Batat, sød kartoffel, rå | sød kartoffel, batat, batater
løg | Løg | FG | 100 | Løg, rå | zittauerløg, gule løg, hvide løg
rødløg | Rødløg | FG | 100 | Løg, rå |
skalotteløg | Skalotteløg | FG | 30 | Løg, rå | skalotteløg, bananskalotteløg, skalotte
forårsløg | Forårsløg | FG | 15 | Forårsløg, rå |
porre | Porre | FG | 200 | Porre, rå | porrer
hvidløg | Hvidløg | FG | 5 | Hvidløg, rå | hvidløgsfed, fed hvidløg
gulerødder | Gulerødder | FG | 80 | Gulerod, uspec., rå | gulerod
pastinak | Pastinak | FG | 150 | Pastinak, rå | pastinakker
persillerod | Persillerod | FG | 100 | Persillerod, rå | persillerødder
knoldselleri | Knoldselleri | FG | 600 | Selleri, rod, rå | selleri, selleriknold
bladselleri | Bladselleri | FG | 40 | Bladselleri, rå | blegselleri, stangselleri
rødbeder | Rødbeder | FG | 150 | Rødbede, rå | rødbede
kål_hvid | Hvidkål | FG | 1000 | Hvidkål, rå |
kål_rød | Rødkål, frisk | FG | 1000 | Rødkål, rå | rødkål, frisk rødkål
rødkål_glas | Rødkål (glas) | KS | 0 | Rødkål, konserves | rødkål på glas, syltet rødkål, rødkål fra glas
grønkål | Grønkål | FG | 0 | Grønkål, rå |
spidskål | Spidskål | FG | 700 | Spidskål, rå |
savoykål | Savoykål | FG | 800 | Savoykål, rå |
kinakål | Kinakål | FG | 800 | Kinakål, rå |
pak_choi | Pak choi | FG | 150 | Pak choi (bok choy), rå | pak choi, bok choy, pakchoi
rosenkål | Rosenkål | FG | 0 | Rosenkål, uspec., rå |
blomkål | Blomkål | FG | 600 | Blomkål, uspecificeret, rå | blomkålshoved, blomkålsbuketter
broccoli | Broccoli | FG | 400 | Broccoli, rå | broccolibuketter
squash | Squash | FG | 300 | Squash, rå | zucchini, courgette, courgetter
aubergine | Aubergine | FG | 300 | Aubergine, rå | auberginer
peberfrugt | Peberfrugt | FG | 150 | Peberfrugt, rød, rå | peberfrugter, rød peberfrugt, grøn peberfrugt, gul peberfrugt, snackpeber
tomater | Tomater | FG | 100 | Tomat, uspec., rå | tomat, bøftomater, blommetomater
cherrytomater | Cherrytomater | FG | 0 | Tomat, uspec., rå | cocktailtomater, cherrytomat
agurk | Agurk | FG | 350 | Agurk, rå | agurker, slangeagurk
salat | Salat (hoved) | FG | 300 | Salat, hovedsalat, rå | salat, hovedsalat, salathoved, icebergsalat, iceberg, romainesalat, hjertesalat, blandet salat, grøn salat, salatblade, salatmix
rucola | Rucola | FG | 0 | Rucola, rå | rucolasalat, ruccola
spinat | Spinat | FG | 0 | Spinat, rå | babyspinat, spinatblade, frossen spinat, hel spinat
champignon | Champignon | FG | 0 | Champignon, rå | champignoner, champignons, svampe, brune champignon, markchampignon, markchampignoner
fennikel | Fennikel | FG | 300 | Fennikel, knold, rå | fennikelknold
asparges | Asparges | FG | 0 | Asparges, grønne, rå | grønne asparges, hvide asparges
græskar | Græskar (hokkaido/butternut) | FG | 1000 | Græskar, hokkaido, dansk, rå | græskar, hokkaido, hokkaidogræskar, butternut, butternut squash
majskolber | Majskolber | FG | 250 | Majskolbe, rå | majskolbe
sukkerærter | Sukkerærter | FG | 0 | Sukkerært (mangetout), rå | sukkerært
bønnespirer | Bønnespirer | FG | 0 | Bønnespirer, uspec., rå |
jordskokker | Jordskokker | FG | 0 | Jordskok, rå | jordskok
radiser | Radiser | FG | 10 | Radise, rå | radise
peberrod | Peberrod | FG | 0 | Peberrod, rå |
majs | Majs (dåse) | KS | 0 | Majs, kerner, konserves | majs, majskerner, dåsemajs, majs på dåse
ærter | Ærter, frosne | FR | 0 | Ærter, grønne, dybfrost | ærter, frosne ærter, grønne ærter, fine ærter
grønne_bønner | Grønne bønner | FR | 0 | Grønne bønner (haricots verts), dybfrost | haricots verts
edamame | Edamamebønner | FR | 0 | Edamamebønner (Sojabønner), pillede, frosne | edamame, edamamebønne
wokgrønt | Wokgrønt (frost) | FR | 0 | Wokmix, dybfrost | wokgrønt, wokblanding, wokmix, wokgrøntsager
ærter_gule | Gule flækærter | KO | 0 | Gule ærter (flækærter), rå | gule ærter, flækærter
kikærter | Kikærter (dåse) | KS | 0 | Kikærter, lyse, kogte, konserves | kikærter, kogte kikærter, kikærter på dåse
kidneybønner | Kidneybønner (dåse) | KS | 0 | Bønner, røde kidney, kogte, konserves | kidneybønner, røde kidneybønner, kidney bønner, røde bønner
hvide_bønner | Hvide bønner (dåse) | KS | 0 | Hvide bønner, tørrede og kogt | hvide bønner, cannellinibønner, butterbeans, smørbønner
sorte_bønner | Sorte bønner (dåse) | KS | 0 | Bønner, sorte, kogte, konserves | sorte bønner
linser | Røde linser | KO | 0 | Linser, røde, tørrede, rå | linser
grønne_linser | Grønne linser | KO | 0 | Linser, grønne, tørrede, rå | brune linser, puy linser, belugalinser
hakkede_tomater | Hakkede tomater (dåse) | KS | 400 | Tomat, flået, konserves | hakkede tomater, flåede tomater, hakkede tomater på dåse, dåsetomater, tomater på dåse, hele flåede tomater
tomatpuré | Tomatpuré | KS | 0 | Tomatpure, koncentreret | tomatkoncentrat, koncentreret tomatpure, tomatpasta
soltørrede_tomater | Soltørrede tomater | KS | 0 | Tomat, soltørret | soltørret tomat, soltørrede tomater i olie
oliven | Oliven | KS | 0 | Oliven, sorte, uden sten, i saltlage | sorte oliven, grønne oliven, kalamata oliven, kalamataoliven
kapers | Kapers | KS | 0 | - |
cornichoner | Cornichoner / syltede agurker | KS | 0 | Agurk, syltet | cornichoner, syltede agurker, syltet agurk, drueagurker, cornichons
kokosmælk | Kokosmælk | KS | 400 | - |
asier | Asier | KS | 0 | Asier, syltede |
agurkesalat | Agurkesalat | KS | 0 | Agurk, syltet |
rødbeder_syltede | Syltede rødbeder | KS | 0 | Rødbede, konserves | rødbeder på glas, syltet rødbede
syltetøj | Ribsgelé/syltetøj | KS | 0 | Syltetøj, uspec. | syltetøj, ribsgele, marmelade, jordbærsyltetøj, hindbærsyltetøj, jordbærmarmelade, hindbærmarmelade, solbærsyltetøj
æbler | Æbler | FG | 150 | Æble, uspec., råt | æble, madæbler, spiseæbler
pærer | Pærer | FG | 150 | Pære, rå | pære
citron | Citron | FG | 100 | Citron, rå | citroner, citronsaft, citronskal
lime | Lime | FG | 60 | Lime, rå | limefrugt, limefrugter, limesaft, limeskal
appelsin | Appelsin | FG | 200 | Appelsin, rå | appelsiner, appelsinskal
bananer | Bananer | FG | 120 | Banan, rå | banan
avocado | Avocado | FG | 150 | Avocado, rå | avocadoer, avokado
mango | Mango | FG | 300 | Mango, rå |
ananas | Ananas | FG | 1000 | Ananas, rå |
vindruer | Vindruer | FG | 0 | Vindrue, rå | vindrue, druer
jordbær | Jordbær | FG | 0 | Jordbær, rå |
hindbær | Hindbær | FG | 0 | Hindbær, rå |
blåbær | Blåbær | FG | 0 | Blåbær, rå |
rabarber | Rabarber | FG | 0 | Rabarber, rå |
svesker | Svesker | KO | 0 | Sveske, rå | sveske, udstenede svesker
dadler | Dadler | KO | 0 | Daddel, tørret | daddel, udstenede dadler
abrikoser_tørrede | Tørrede abrikoser | KO | 0 | Abrikos, tørret | tørret abrikos
persille | Persille | FG | 0 | Persille, rå | bredbladet persille, kruspersille
dild | Dild | FG | 0 | Dild, rå |
purløg | Purløg | FG | 0 | Purløg, rå |
basilikum | Basilikum | FG | 0 | - | basilikumblade
koriander | Koriander, frisk | FG | 0 | Koriander, blade, friske | koriander, korianderblade
mynte | Mynte | FG | 0 | - | mynteblade
timian | Timian | FG | 0 | - | tørret timian, timiankviste
rosmarin | Rosmarin | FG | 0 | - | tørret rosmarin, rosmarinkviste
ingefær | Ingefær | FG | 15 | Ingefær, rod, rå | ingefærrod
chili | Chili, frisk | FG | 10 | Peber, chili, rå | chili, rød chili, grøn chili, chilipeber, chilier, chilifrugt
æg | Æg | ME | 55 | Æg, høne, skrabehøns, rå | sammenpisket æg
æggeblommer | Æggeblommer | ME | 18 | Æg, høne, blomme, rå | æggeblomme, pasteuriserede æggeblommer
æggehvider | Æggehvider | ME | 32 | Æg, høne, æggehvide, rå | æggehvide, pasteuriserede æggehvider
mælk | Letmælk | ME | 0 | Letmælk, konventionel (ikke-økologisk) | mælk, letmælk 1.5, mælk 1.5
sødmælk | Sødmælk | ME | 0 | Sødmælk, konventionel (ikke-økologisk) | sødmælk 3.5, mælk 3.5
minimælk | Minimælk | ME | 0 | Minimælk, 0.5 % fedt | minimælk 0.4, minimælk 0.5, mælk 0.4, mælk 0.5
skummetmælk | Skummetmælk | ME | 0 | Skummetmælk | skummetmælk 0.1, mælk 0.1
kærnemælk | Kærnemælk | ME | 0 | Kærnemælk |
fløde | Piskefløde | ME | 0 | Fløde 38 %, piskefløde | fløde, piskefløde 38, fløde 38
madlavningsfløde | Madlavningsfløde 9 % | ME | 0 | Fløde 9 % | madlavningsfløde, madlavningsfløde 8, madlavningsfløde 7, fløde 9, madfløde
creme_fraiche | Creme fraiche 18 % | ME | 0 | Creme fraiche 18 % | creme fraiche
creme_fraiche_38 | Creme fraiche 38 % | ME | 0 | Creme fraiche 38 % |
creme_fraiche_9 | Creme fraiche 9 % | ME | 0 | Syrnet fløde 9 % (Fraiche 9%) | fraiche 9, creme fraiche 8, creme fraiche 6
skyr | Skyr / græsk yoghurt | ME | 0 | Skyr, 0.2 % fedt | skyr, græsk yoghurt, skyr naturel, tyrkisk yoghurt
yoghurt | Yoghurt naturel | ME | 0 | Yoghurt naturel, sødmælk | yoghurt
hytteost | Hytteost | ME | 0 | Hytteost, 20+ |
smør | Smør | ME | 0 | Smør, saltet | saltet smør, usaltet smør
margarine | Margarine | ME | 0 | Margarine, gennemsnit | bagemargarine, plantemargarine, stegemargarine
ost | Revet ost (mozzarella/cheddar) | ME | 0 | Pizza topping (Revet ost, Mozzarella) | revet ost, ost, revet mozzarella, revet cheddar, cheddar, cheddarost, pizzaost, gratineringsost
mozzarella | Mozzarella (frisk) | ME | 125 | Mozzarella, 30+ | mozzarella, frisk mozzarella, mozzarellaost, bøffelmozzarella
ost_skiver | Skiveost 30+ | ME | 0 | Ost, fast, 30+, alle typer | skiveost, osteskiver, ost i skiver, skæreost, danbo
parmesan | Parmesan | ME | 0 | Parmesan, 32+ | parmesanost, parmigiano reggiano, parmigiano, grana padano
feta | Feta | ME | 0 | Feta, 40+ | fetaost, salattern, salatost, feta i tern
flødeost | Flødeost | ME | 0 | Flødeost, 45-55+ | flødeost naturel, philadelphia, friskost, neutral flødeost
gær | Gær | ME | 50 | Bagegær, presset, rå | frisk gær
remoulade | Remoulade | KR | 0 | Remoulade |
mayonnaise | Mayonnaise | KR | 0 | Mayonnaise | mayo
ketchup | Ketchup | KR | 0 | Tomatketchup | tomatketchup
sennep | Sennep | KR | 0 | Sennep, gul, færdiglavet | dijonsennep, dijon sennep, grov sennep, grovkornet sennep, sød sennep, stærk sennep, fiskesennep, gul sennep, dijon
sojasovs | Sojasovs | KR | 0 | Soja sauce | soja, sojasauce, soya, soyasauce, soyasovs, soja sauce, lys soja, mørk soja, tamari
sovsekulør | Brun sovs (jævning, bouillon) | KR | 0 | - | brun sovs, sovsejævner, brun sovsejævner
bouillon | Bouillon | KR | 0 | Bouillon, hønsekød, spiseklar | hønsebouillon, grøntsagsbouillon, oksebouillon, kalvebouillon, kalvefond, hønsefond, oksefond, fond, grøntsagsfond, kyllingebouillon, kyllingefond, fiskebouillon, fiskefond
bouillonterning | Bouillonterning | KR | 10 | Bouillon, oksekød, koncentreret, terning | bouillonterninger, hønsebouillonterning, grøntsagsbouillonterning, oksebouillonterning, suppeterning
karry | Karry | KR | 0 | Karry, pulver | karrypulver, madras karry, mild karry, stærk karry
karrypasta | Karrypasta | KR | 0 | - | rød karrypasta, grøn karrypasta, gul karrypasta
taco_krydderi | Taco-krydderi | KR | 0 | - | tacokrydderi, taco krydderiblanding, tacokrydderiblanding, fajita krydderi
paprika | Paprika | KR | 0 | - | sød paprika, paprikapulver, edelsüss paprika
spidskommen | Spidskommen | KR | 0 | Spidskommen, rå | stødt spidskommen, hel spidskommen
kardemomme | Kardemomme | KR | 0 | - | stødt kardemomme
muskatnød | Muskatnød | KR | 0 | Muskatnød, hel | muskat, stødt muskatnød, revet muskatnød
gurkemeje | Gurkemeje | KR | 0 | - | stødt gurkemeje
garam_masala | Garam masala | KR | 0 | - |
chiliflager | Chiliflager / cayennepeber | KR | 0 | - | chiliflager, cayennepeber, cayenne, chilipulver, stødt chili, tørret chili
oregano | Oregano | KR | 0 | - | tørret oregano
laurbærblade | Laurbærblade | KR | 1 | - | laurbærblad, laurbær
hvidløgspulver | Hvidløgspulver | KR | 0 | Hvidløg, tørret, pulver |
vanilje | Vanilje (stang) | KR | 3 | - | vanilje, vaniljestang, vaniljestænger, vaniljekorn
kanel | Kanel | KR | 3 | Kanel, stang | stødt kanel, kanelstang, kanelstænger, hel kanel
nelliker | Nelliker | KR | 1 | - | nellike, hele nelliker, stødt nellike, stødte nelliker
allehånde | Allehånde | KR | 0 | - | stødt allehånde
stjerneanis | Stjerneanis | KR | 1 | - |
kommen | Kommen | KR | 0 | Kommen, rå |
fennikelfrø | Fennikelfrø | KR | 0 | Fennikel, frø |
korianderfrø | Korianderfrø | KR | 0 | Koriander, frø | stødt koriander, hele korianderfrø
safran | Safran | KR | 0 | - |
pesto | Pesto | KR | 0 | Pesto, basilikum | grøn pesto, basilikumpesto
eddike | Eddike | KR | 0 | Eddike | lagereddike, hvidvinseddike, æblecidereddike, æbleeddike, rødvinseddike, riseddike
balsamico | Balsamicoeddike | KR | 0 | - | balsamico, balsamicoeddike, balsamico eddike, balsamisk eddike
worcestershiresauce | Worcestershiresauce | KR | 0 | - | worcestershire sauce, worcestersauce, engelsk sauce
fiskesauce | Fiskesauce | KR | 0 | - | fish sauce, fiskesovs
østerssauce | Østerssauce | KR | 0 | - | oyster sauce, østerssovs
sweet_chili | Sweet chili sauce | KR | 0 | - | sweet chili, sweet chilisauce, sød chilisauce, sweet chili sovs
bbq_sauce | Barbecuesauce | KR | 0 | Sauce, barbeque | barbecuesauce, bbq sauce, barbecue sauce, bbqsauce, barbecuesovs
tahin | Tahin | KR | 0 | Tahin, lys | tahini
olie | Olie | KO | 0 | Rapsolie | rapsolie, madolie, solsikkeolie, neutral olie, smagsneutral olie, vindruekerneolie
olivenolie | Olivenolie | KO | 0 | Olivenolie | jomfruolivenolie, ekstra jomfruolivenolie, ekstra jomfru olivenolie
sesamolie | Sesamolie | KO | 0 | Sesamolie |
kokosolie | Kokosolie | KO | 0 | Kokosolie |
mel | Hvedemel | KO | 0 | Hvedemel | mel
rugmel | Rugmel | KO | 0 | Rugmel, groft, fuldkornsrugmel | groft rugmel, fuldkornsrugmel
grahamsmel | Grahamsmel / fuldkornshvedemel | KO | 0 | Grahamsmel, fuldkornshvedemel | grahamsmel, fuldkornshvedemel, fuldkornsmel
durummel | Durummel | KO | 0 | Hvedemel, durum | durum, tipo 00
speltmel | Speltmel | KO | 0 | Speltmel, sigtet | sigtet speltmel
majsstivelse | Majsstivelse (maizena) | KO | 0 | Majsstivelse | majsstivelse, maizena
kartoffelmel | Kartoffelmel | KO | 0 | Kartoffelmel |
bagepulver | Bagepulver | KO | 0 | Bagepulver |
natron | Natron | KO | 0 | - | tvekulsurt natron
tørgær | Tørgær | KO | 0 | Gær, tørret | tørret gær
rasp | Rasp | KO | 0 | Rasp | panko, pankorasp
sukker | Sukker | KO | 0 | Sukker, stødt melis (sakkarose) | hvidt sukker, melis, stødt melis, strøsukker
flormelis | Flormelis | KO | 0 | Sukker, stødt melis (sakkarose) |
brun_farin | Brun farin | KO | 0 | Sukker, brun farin | farin, mørk farin, lys farin, brunt sukker
rørsukker | Rørsukker | KO | 0 | Sukker, brunt rørsukker | muscovadosukker, lyst rørsukker
vaniljesukker | Vaniljesukker | KO | 0 | Sukker, stødt melis (sakkarose) |
honning | Honning | KO | 0 | Honning | flydende honning, akaciehonning
sirup | Sirup | KO | 0 | Sirup | lys sirup, mørk sirup, ahornsirup
kakao | Kakao | KO | 0 | Kakao, pulver | kakaopulver
chokolade | Mørk chokolade | KO | 0 | Chokolade, mørk | chokolade, mørk chokolade 70
marcipan | Marcipan | KO | 0 | Marcipan |
kokosmel | Kokosmel | KO | 0 | Kokosmel |
havregryn | Havregryn | KO | 0 | Havregryn, uspec. | finvalsede havregryn, grovvalsede havregryn
ris | Ris | KO | 0 | Ris, polerede, rå | løse ris, basmatiris, jasminris, parboiled ris, langkornede ris, hvide ris
brune_ris | Brune ris | KO | 0 | Ris, brune, rå | fuldkornsris, brun ris
risottoris | Risottoris | KO | 0 | Ris, polerede, rå | arborioris, arborio ris
risengrød_ris | Grødris | KO | 0 | Risengryn, grødris, polerede, rå | risengryn, risengrødsris
spaghetti | Spaghetti | KO | 0 | Pasta, rå |
pasta | Pasta (penne, skruer) | KO | 0 | Pasta, rå | pasta, penne, pastaskruer, fusilli, makaroni, farfalle, pastasløjfer, tagliatelle, rigatoni, pastarør, fettuccine, linguine, båndpasta
fuldkornspasta | Fuldkornspasta | KO | 0 | Makaroni, spaghetti, fuldkorns-, rå | fuldkornsspaghetti, fuldkornspenne
lasagneplader | Lasagneplader | KO | 18 | Pasta, rå | lasagne plader, cannelloni, cannellonirør
nudler | Nudler | KO | 0 | Pasta, rå | ægnudler, wok nudler, woknudler, risnudler, glasnudler, ramen nudler, udon nudler
couscous | Couscous / bulgur | KO | 0 | Bulgur, parboiled, rå | couscous, bulgur, perlecouscous
quinoa | Quinoa | KO | 0 | Quinoa, hvid, rå |
perlebyg | Perlebyg | KO | 0 | Perlebyg | perlespelt, perlerug
mandler | Mandler | KO | 0 | Mandel, rå | mandel, smuttede mandler, mandelsplitter, mandelflager
valnødder | Valnødder | KO | 0 | Valnød, tørret | valnød, valnøddekerner
hasselnødder | Hasselnødder | KO | 0 | Hasselnød, tørret | hasselnød, hasselnøddekerner
cashewnødder | Cashewnødder | KO | 0 | Cashewnød, tørristet | cashewnød, cashew, cashews
peanuts | Peanuts | KO | 0 | Peanuts, (jordnød, ristet og saltet) | jordnødder, saltede peanuts, usaltede peanuts
peanutbutter | Peanutbutter | KO | 0 | Jordnøddesmør | jordnøddesmør
pinjekerner | Pinjekerner | KO | 0 | Pinjekerner, tørret |
sesamfrø | Sesamfrø | KO | 0 | Sesamfrø, hele | sesam
solsikkekerner | Solsikkekerner | KO | 0 | Solsikkefrø, afskallede, tørrede | solsikkefrø
græskarkerner | Græskarkerner | KO | 0 | Græskarkerner, tørret |
hørfrø | Hørfrø | KO | 0 | Hørfrø, rå |
chiafrø | Chiafrø | KO | 0 | Chiafrø |
rosiner | Rosiner | KO | 0 | Rosin uden kerner | rosin
husblas | Husblas | KO | 2 | Gelatine | gelatine
tortillas | Tortillas | BB | 40 | Hvedebrød, pitabrød, fint | tortilla, hvedetortillas, tortillapandekager, madpandekager, wraps, tortillawraps, fuldkornstortillas, tortillabrød
tacoskaller | Tacoskaller | KO | 12 | - | taco skaller, tacoshells, taco shells
pitabrød | Pitabrød | BB | 60 | Hvedebrød, pitabrød, fint | pita, pitabrød fint, pitabrød groft
naan | Naanbrød | BB | 120 | Hvedebrød, pitabrød, fint | naan, nanbrød
rugbrød | Rugbrød | BB | 0 | Rugbrød, fuldkorn, industrifremstillet |
franskbrød | Franskbrød | BB | 0 | Franskbrød | hvidt brød, lyst brød, landbrød
flute | Flûtes / baguette | BB | 300 | Flûte, fint, industrifremstillet | flute, flutes, baguette, baguettes
toastbrød | Toastbrød | BB | 25 | Hvedebrød, toastbrød, fint, industrifremstillet | sandwichbrød
burgerboller | Burgerboller | BB | 60 | Hvedebrød, bolle, fin, industrifremstillet | burgerbolle, boller, briocheboller
pølsebrød | Pølsebrød | BB | 40 | Pølsebrød | hotdogbrød
pizzadej | Pizzadej | BB | 0 | Hvedebrød, italiensk type, stort, detailbageri | pizzabund, pizzabunde
butterdej | Butterdej | FR | 0 | Croissant | butterdejsplader
pommes_frites | Pommes frites (frost) | FR | 0 | Pommes frites, bølgeskårne, dybfrost | pommes frites, fritter, pomfritter
fiskefrikadeller | Fiskefrikadeller (færdige) | KF | 0 | Fiskefrikadelle | fiskefrikadeller
fiskefilet_pane | Panerede fiskefileter (frost) | FR | 0 | Rødspætte, filet, paneret, dybfrost | panerede fiskefileter, paneret fiskefilet, fiskefilet, fiskefileter, panerede rødspættefileter
kartoffelmos_pulver | Kartoffelmospulver | KO | 0 | Kartoffelmos, pulver uden tørmælk | kartoffelmos pulver
tomatsuppe | Tomatsuppe base (passata) | KS | 0 | Tomat, flået, konserves | passata, tomatpassata, tomatsauce, pizzasauce, tomatsovs, siede tomater, mosede tomater
tofu | Tofu | ME | 0 | Tofu, sojabønneost | fast tofu
appelsinjuice | Appelsinjuice | KO | 0 | Appelsinjuice | appelsinsaft
æblejuice | Æblejuice | KO | 0 | Æblejuice | æblemost
hvidvin | Hvidvin | KO | 0 | Hvidvin, tør | tør hvidvin
rødvin | Rødvin | KO | 0 | Rødvin, uspec. |
øl | Øl | KO | 0 | Pilsner, almindelig, 4-5 % vol. | pilsner, lys øl
"""

# Grams in a dl, where it is not 100: "2 dl hvedemel" is 120 g, not 200.
DL = {
    "mel": 60, "rugmel": 55, "grahamsmel": 60, "durummel": 65, "speltmel": 60, "sukker": 85, "flormelis": 60,
    "brun_farin": 70, "rørsukker": 85, "vaniljesukker": 80, "havregryn": 35, "ris": 85, "risottoris": 85,
    "brune_ris": 85, "risengrød_ris": 85, "rasp": 50, "ost": 40, "parmesan": 40, "kakao": 40, "kartoffelmel": 70,
    "majsstivelse": 50, "mandler": 60, "valnødder": 45, "hasselnødder": 60, "cashewnødder": 60, "peanuts": 65,
    "pinjekerner": 60, "rosiner": 60, "linser": 85, "grønne_linser": 85, "ærter_gule": 85, "couscous": 80,
    "quinoa": 75, "perlebyg": 80, "ærter": 60, "majs": 70, "kokosmel": 35, "sesamfrø": 60, "solsikkekerner": 60,
    "græskarkerner": 60, "hørfrø": 65, "chiafrø": 70, "pasta": 40, "fuldkornspasta": 40, "honning": 140,
    "sirup": 140, "olie": 92, "olivenolie": 92, "sesamolie": 92, "kokosolie": 92, "persille": 15, "dild": 15,
    "purløg": 15, "basilikum": 10, "koriander": 10, "mynte": 10, "timian": 15, "rosmarin": 15, "spinat": 12,
    "rucola": 10, "feta": 60, "bagepulver": 80, "tørgær": 60, "karry": 45, "paprika": 45, "spidskommen": 45,
    "kanel": 50, "kardemomme": 45, "gurkemeje": 50, "oregano": 15, "chiliflager": 35, "garam_masala": 45,
    "hvidløgspulver": 55, "muskatnød": 45, "taco_krydderi": 50, "blåbær": 60, "hindbær": 55, "jordbær": 60,
    "tomatpuré": 110, "ketchup": 110, "sojasovs": 115, "kikærter": 70, "kidneybønner": 75, "hvide_bønner": 75,
    "sorte_bønner": 75, "dadler": 70, "abrikoser_tørrede": 65, "svesker": 70, "sukkerærter": 40, "edamame": 65,
    "bønnespirer": 40, "champignon": 35, "oliven": 60, "chokolade": 65,
}

# The share of what is bought that is eaten, where it is far from all of it:
# bones, shells and peel, and the fat that melts off a duck. The shopping
# list has the bought weight; the nutrition counts this share of it.
EATEN = {
    "kylling_hel": 0.65, "kyllingelår": 0.8, "and": 0.4, "andebryst": 0.6, "lammekølle": 0.8, "muslinger": 0.3,
    "æg": 0.88, "bananer": 0.65, "appelsin": 0.7, "avocado": 0.7, "mango": 0.7, "ananas": 0.55, "majskolber": 0.55,
}

# What a tin, a jar, a packet or a bunch of it weighs, where the usual guess is far off.
TIN = {"tun": 185, "majs": 300, "makrel": 125, "tomatpuré": 70, "ananas": 340}
JAR = {"pesto": 190, "oliven": 170, "kapers": 100, "sennep": 200, "soltørrede_tomater": 280, "rødkål_glas": 700,
       "asier": 400, "rødbeder_syltede": 400, "agurkesalat": 400, "cornichoner": 350}
PACKET = {"gær": 50, "bacon": 150, "flødeost": 200, "feta": 200, "tofu": 300, "pasta": 500, "spaghetti": 500,
          "butterdej": 275, "lasagneplader": 250, "tørgær": 11, "røget_laks": 150}
BUNCH = {"gulerødder": 500, "radiser": 150, "forårsløg": 100, "asparges": 500}
SLICE = {"rugbrød": 45, "franskbrød": 35, "toastbrød": 25, "bacon": 15, "skinke": 20, "ost_skiver": 20,
         "lufttørret_skinke": 12, "spegepølse": 5, "røget_laks": 25, "citron": 10, "agurk": 5, "ananas": 80}
# With no amount at all ("olie til stegning"): what is usually meant.
SOME = {"olie": 15, "olivenolie": 15, "sesamolie": 10, "kokosolie": 15, "smør": 20, "margarine": 20}

INGREDIENTS: dict[str, dict] = {}
ALIASES: dict[str, str] = {}          # words.key(name) -> ingredient key

for _line in _RAW.strip().splitlines():
    _k, _name, _code, _piece, _frida, _other = (x.strip() for x in _line.split("|"))
    assert _k not in INGREDIENTS, _line
    _names = [_name] + [a.strip() for a in _other.split(",") if a.strip()]
    INGREDIENTS[_k] = {"key": _k, "name": _name, "group": _CODES[_code], "piece": int(_piece),
                       "hint": "" if _frida == "-" else _frida, "aliases": _names,
                       "dl": DL.get(_k, 100), "eaten": EATEN.get(_k, 1.0)}
    for _a in _names:
        _ak = _key(_a)
        assert _ak, _line
        assert ALIASES.get(_ak, _k) == _k, f"{_a!r} is a name of both {ALIASES[_ak]} and {_k}"
        ALIASES[_ak] = _k

for _d in (DL, EATEN, TIN, JAR, PACKET, BUNCH, SLICE, SOME):
    assert all(k in INGREDIENTS for k in _d), [k for k in _d if k not in INGREDIENTS]
