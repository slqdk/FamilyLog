"""The built-in Danish dishes (Madplan 0.6.0).

One line per dish, for 4 people:

    name | category | minutes | tags | ingredient grams, ingredient grams, ...

- category: one of CATEGORIES (the sections of the dish list).
- minutes: the time from start to table, roughly.
- tags: hverdag (works on a weekday), weekend, børn (children like it),
  billig, fest, vegetar.
- ingredients: keys of ingredients.py with grams for the whole dish (liquids
  in ml, taken as grams). Salt, pepper and small spices are left out - they
  make no difference to the shopping or the nutrition.

The dishes are seeded with a stable slug, so a later version can add dishes
without touching the family's own ones or their favourites.
"""
from __future__ import annotations

import re

from .ingredients import INGREDIENTS

CATEGORIES = ["Danske klassikere", "Kød", "Kylling", "Fisk", "Vegetar", "Pasta", "Supper & gryder",
              "Fra hele verden", "Weekend & fest"]
TAGS = ["hverdag", "weekend", "børn", "billig", "fest", "vegetar"]

_RAW = """
Frikadeller med kartofler og brun sovs | Danske klassikere | 50 | hverdag børn billig | hakket_svinekalv 500, løg 100, æg 55, mel 30, mælk 100, kartofler 1000, sovsekulør 40, smør 30, rødkål_glas 300
Frikadeller med kartoffelsalat | Danske klassikere | 50 | hverdag børn | hakket_svinekalv 500, løg 150, æg 55, mel 30, mælk 100, nye_kartofler 1000, creme_fraiche 200, purløg 20, smør 30
Stegt flæsk med persillesovs | Danske klassikere | 45 | hverdag | stegeflæsk 800, kartofler 1200, smør 40, mel 40, mælk 500, persille 40, rødbeder_syltede 200
Boller i karry | Danske klassikere | 50 | hverdag børn billig | hakket_svinekalv 500, løg 150, æg 55, mel 70, mælk 100, smør 40, karry 10, porre 200, ris 300, bouillon 600
Biksemad med spejlæg | Danske klassikere | 30 | hverdag billig | kartofler 800, løg 200, hamburgerryg 300, æg 220, smør 30, rødbeder_syltede 200
Hakkebøf med bløde løg | Danske klassikere | 35 | hverdag børn | hakket_okse 600, løg 300, smør 40, kartofler 1000, sovsekulør 40, rødbeder_syltede 200
Krebinetter med ærter og gulerødder | Danske klassikere | 40 | hverdag børn | hakket_svinekalv 600, æg 55, rasp 80, smør 40, kartofler 1000, ærter 300, gulerødder 300
Medisterpølse med stuvet hvidkål | Danske klassikere | 45 | hverdag billig | medister 700, kål_hvid 800, mælk 500, smør 30, mel 30, kartofler 1000
Medisterpølse med rødkål og kartofler | Danske klassikere | 45 | hverdag billig | medister 700, rødkål_glas 400, kartofler 1000, sovsekulør 30
Brændende kærlighed | Danske klassikere | 40 | hverdag billig børn | kartofler 1200, mælk 150, smør 50, bacon 300, løg 300, rødbeder_syltede 200
Mørbradbøffer med bløde løg | Danske klassikere | 40 | hverdag | mørbrad 700, løg 300, smør 40, fløde 200, kartofler 1000, sovsekulør 30
Hamburgerryg med stuvet spinat | Danske klassikere | 40 | hverdag | hamburgerryg 800, spinat 500, mælk 300, smør 30, mel 30, kartofler 1000
Hamburgerryg med flødekartofler | Danske klassikere | 75 | weekend | hamburgerryg 800, kartofler 1200, fløde 400, hvidløg 10, ost 100
Skipperlabskovs | Danske klassikere | 120 | weekend billig | oksebryst 800, kartofler 1200, løg 300, smør 30, purløg 20, rugbrød 200, rødbeder_syltede 200
Gule ærter | Danske klassikere | 180 | weekend billig | ærter_gule 500, hamburgerryg 600, medister 400, gulerødder 300, porre 300, knoldselleri 300, løg 200, kartofler 600
Æggekage med flæsk | Danske klassikere | 30 | hverdag billig | æg 440, mælk 200, mel 20, stegeflæsk 400, tomater 300, purløg 20, rugbrød 300
Kogt torsk med sennepssovs | Danske klassikere | 40 | weekend | torsk 800, kartofler 1000, smør 40, mel 30, mælk 400, sennep 40, æg 110, rødbeder_syltede 200
Stegt rødspætte med persillesovs | Danske klassikere | 35 | hverdag | rødspætte 700, rasp 60, æg 55, smør 50, kartofler 1000, mel 30, mælk 400, persille 30
Fiskefrikadeller med remoulade | Danske klassikere | 35 | hverdag børn | fiskefars 600, løg 100, æg 55, mel 30, kartofler 1000, remoulade 150, citron 100
Stegt sild med løg | Danske klassikere | 40 | hverdag billig | sild 600, mel 40, smør 40, løg 200, kartofler 1000, rugbrød 200
Rødkålssalat og frikadeller på rugbrød | Danske klassikere | 30 | hverdag | hakket_svinekalv 400, løg 100, æg 55, rugbrød 400, kål_rød 300, appelsin 200, smør 30
Forloren hare | Danske klassikere | 90 | weekend | hakket_svinekalv 700, bacon 150, løg 100, æg 55, rasp 50, fløde 300, kartofler 1000, syltetøj 100, sovsekulør 30
Hakkebøf med spejlæg | Danske klassikere | 30 | hverdag | hakket_okse 600, æg 220, løg 200, smør 30, kartofler 1000, sovsekulør 30
Kalvefrikassé | Danske klassikere | 120 | weekend | oksegullasch 800, gulerødder 300, porre 200, ærter 200, smør 40, mel 40, mælk 300, kartofler 1000
Hønsekødssuppe med boller | Danske klassikere | 150 | weekend | kylling_hel 1400, gulerødder 300, porre 300, knoldselleri 200, mel 100, smør 50, æg 110, mælk 150, hakket_svinekalv 300
Sprængt oksebryst med peberrodssovs | Danske klassikere | 180 | weekend fest | oksebryst 1200, gulerødder 300, porre 200, smør 40, mel 40, fløde 200, kartofler 1000
Stuvede kartofler og pølser | Danske klassikere | 30 | hverdag børn billig | kartofler 1000, mælk 500, smør 30, mel 30, pølser 600, persille 20
Pandekager med syltetøj | Danske klassikere | 30 | hverdag børn billig vegetar | mel 250, mælk 600, æg 165, smør 30, sukker 30, syltetøj 200
Æbleflæsk | Danske klassikere | 35 | hverdag billig | stegeflæsk 700, æbler 600, løg 200, sukker 20, rugbrød 300
Leverpostej med bacon og champignon | Danske klassikere | 25 | hverdag børn | leverpostej 400, bacon 200, champignon 250, rugbrød 400, agurkesalat 150, smør 30
Hvid labskovs | Danske klassikere | 120 | weekend billig | oksegullasch 700, kartofler 1200, løg 300, bouillon 600, smør 30, rugbrød 200
Tarteletter med høns i asparges | Danske klassikere | 90 | weekend fest | kylling_hel 1400, smør 50, mel 50, mælk 300, fløde 200, butterdej 300, persille 20
Flæskesteg med rødkål og brunede kartofler | Danske klassikere | 150 | weekend fest | flæskesteg 1600, kartofler 1200, sukker 80, smør 40, rødkål_glas 500, sovsekulør 40
Oksesteg med sovs og waldorfsalat | Danske klassikere | 120 | weekend fest | oksesteg 1200, kartofler 1000, fløde 300, sovsekulør 30, æbler 300, bladselleri 150, mayonnaise 80, fløde 100
Stegt and med rødkål | Danske klassikere | 240 | fest | and 2500, æbler 300, svesker 150, kartofler 1200, sukker 80, rødkål_glas 500, sovsekulør 40
Risalamande | Danske klassikere | 60 | fest vegetar | risengrød_ris 200, sødmælk 1000, fløde 400, mandler 80, sukker 40
Risengrød | Danske klassikere | 60 | hverdag børn billig vegetar | risengrød_ris 300, sødmælk 1500, smør 40, kanel 5, sukker 30
Øllebrød | Danske klassikere | 30 | hverdag billig vegetar | rugbrød 400, mælk 300, fløde 200, sukker 50, citron 50
Kartoffelmad med purløg | Danske klassikere | 20 | hverdag vegetar | rugbrød 400, nye_kartofler 600, mayonnaise 100, purløg 20, smør 20
Hakket oksekød i karrysovs med ris | Danske klassikere | 30 | hverdag børn billig | hakket_okse 500, løg 150, karry 10, mel 30, mælk 400, ris 300, æbler 150
Millionbøf med kartoffelmos | Danske klassikere | 35 | hverdag børn billig | hakket_okse 500, løg 150, sovsekulør 30, kartofler 1000, mælk 150, smør 40, rødbeder_syltede 200
Wienerschnitzel | Danske klassikere | 40 | weekend | skinkeschnitzel 700, æg 110, rasp 120, mel 40, smør 60, kartofler 1000, ærter 300, citron 100
Karbonader med ærter og gulerødder | Danske klassikere | 35 | hverdag børn | hakket_svin 600, æg 55, rasp 100, smør 40, kartofler 1000, ærter 300, gulerødder 300
Svinekoteletter i fad | Kød | 60 | hverdag | koteletter 800, champignon 250, løg 150, fløde 300, peberfrugt 150, ris 300
Stegte svinekoteletter med kartofler | Kød | 35 | hverdag | koteletter 800, kartofler 1000, smør 30, sovsekulør 30, grønne_bønner 300
Svinemørbrad i flødesovs | Kød | 40 | hverdag | mørbrad 700, champignon 250, løg 100, fløde 300, ris 300, broccoli 400
Mørbradgryde med champignon | Kød | 45 | hverdag børn | mørbrad 700, champignon 300, løg 150, fløde 300, tomatpuré 40, ris 300
Hakkebøf med grøntsager i ovn | Kød | 50 | hverdag | hakket_okse 600, kartofler 800, gulerødder 300, rødløg 150, peberfrugt 150, olie 30
Kødboller i tomatsovs | Kød | 45 | hverdag børn billig | hakket_svinekalv 500, løg 100, æg 55, rasp 40, hakkede_tomater 800, hvidløg 10, spaghetti 400
Kødsovs med kartofler | Kød | 40 | hverdag billig | hakket_okse 500, løg 150, gulerødder 200, hakkede_tomater 400, tomatpuré 40, kartofler 1000
Farsbrød med kartofler og sovs | Kød | 75 | hverdag børn | hakket_svinekalv 700, løg 100, æg 55, rasp 50, mælk 100, bacon 100, kartofler 1000, sovsekulør 30
Kalkunbryst med grøntsager | Kød | 50 | hverdag | kalkun 700, gulerødder 300, broccoli 300, kartofler 800, olie 30, creme_fraiche 200
Oksebøf med pommes frites og bearnaise | Kød | 40 | weekend fest | bøf 700, pommes_frites 800, smør 150, æg 110, salat 300, tomater 200
Entrecote med kartoffelbåde og salat | Kød | 45 | weekend fest | bøf 800, kartofler 1000, olie 40, salat 300, tomater 200, agurk 200, hvidløg 10
Grillet nakkekotelet med kartoffelsalat | Kød | 40 | weekend | nakkefilet 900, nye_kartofler 1000, creme_fraiche 200, rødløg 100, purløg 20, salat 200
Lammekølle med hvidløg og kartofler | Kød | 150 | weekend fest | lammekølle 1800, hvidløg 30, kartofler 1200, olie 40, grønne_bønner 400
Pulled pork i burgerboller | Kød | 300 | weekend børn | nakkefilet 1500, burgerboller 480, kål_hvid 300, gulerødder 200, mayonnaise 100, ketchup 100
Stegt medister med grønkål | Kød | 50 | hverdag | medister 700, grønkål 500, fløde 200, smør 20, kartofler 1000, sukker 40
Pølsehorn og salat | Kød | 40 | hverdag børn | pizzadej 500, pølser 400, salat 200, agurk 200, tomater 200
Hotdogs | Kød | 20 | hverdag børn billig | pølser 600, pølsebrød 320, ketchup 80, sennep 50, remoulade 80, løg 100, agurkesalat 100
Kyllingebryst med ris og karrysovs | Kylling | 35 | hverdag børn | kyllingebryst 600, karry 10, madlavningsfløde 300, løg 100, ris 300, broccoli 400
Kylling i ovn med kartofler | Kylling | 75 | hverdag børn | kyllingelår 1000, kartofler 1000, olie 30, gulerødder 300, salat 200
Helstegt kylling med agurkesalat | Kylling | 90 | weekend børn | kylling_hel 1400, kartofler 1000, smør 40, agurkesalat 200, sovsekulør 30
Kyllingegryde med champignon og fløde | Kylling | 40 | hverdag børn | kyllingebryst 600, champignon 250, løg 100, madlavningsfløde 300, pasta 400
Kyllingesalat med pasta | Kylling | 30 | hverdag | kyllingebryst 500, pasta 300, salat 200, tomater 200, agurk 200, majs 150, creme_fraiche 150
Kyllingespyd med tzatziki | Kylling | 40 | weekend | kyllingebryst 700, peberfrugt 300, rødløg 150, skyr 300, agurk 200, hvidløg 10, ris 300
Kylling med kokos og grøntsager | Kylling | 35 | hverdag | kyllingebryst 600, kokosmælk 400, karry 10, peberfrugt 200, squash 300, ris 300
Kyllingeburger | Kylling | 30 | hverdag børn | kyllingebryst 600, burgerboller 480, salat 150, tomater 200, agurk 150, mayonnaise 80
Kyllingefrikadeller med kartoffelsalat | Kylling | 45 | hverdag børn | hakket_kylling 600, løg 100, æg 55, rasp 40, nye_kartofler 1000, creme_fraiche 200, purløg 20
Butter chicken | Kylling | 45 | hverdag | kyllingelår 700, smør 50, løg 150, hvidløg 15, ingefær 15, tomatpuré 60, hakkede_tomater 400, fløde 200, ris 300
Kylling tikka masala | Kylling | 45 | hverdag | kyllingebryst 700, skyr 150, løg 150, hvidløg 15, ingefær 15, hakkede_tomater 400, fløde 150, ris 300
Kylling i sød-sur sovs | Kylling | 35 | hverdag børn | kyllingebryst 600, peberfrugt 200, løg 100, ketchup 80, sojasovs 30, sukker 30, ris 300
Kyllingenuggets med pommes frites | Kylling | 35 | hverdag børn | kyllingebryst 600, æg 55, rasp 100, mel 40, pommes_frites 800, ketchup 80, gulerødder 200
Kyllingewraps | Kylling | 25 | hverdag børn | kyllingebryst 600, tortillas 320, salat 150, tomater 200, agurk 150, majs 150, creme_fraiche 150
Kylling med ris og broccoli | Kylling | 30 | hverdag billig | kyllingebryst 600, ris 300, broccoli 500, sojasovs 30, olie 20
Kyllingelasagne | Kylling | 75 | weekend børn | hakket_kylling 500, løg 100, hakkede_tomater 800, lasagneplader 250, mælk 500, smør 40, mel 40, ost 150
Thai rød karry med kylling | Kylling | 35 | hverdag | kyllingebryst 600, kokosmælk 400, peberfrugt 200, grønne_bønner 200, koriander 20, ris 300
Kyllingesuppe med nudler | Kylling | 35 | hverdag billig | kyllingebryst 400, bouillon 1200, nudler 200, gulerødder 200, porre 150, ingefær 10
Andebryst med appelsinsovs | Kylling | 45 | weekend fest | andebryst 900, appelsin 400, fløde 200, kartofler 1000, sovsekulør 20
Laks i ovn med kartofler og spinat | Fisk | 40 | hverdag | laks 600, kartofler 1000, spinat 300, citron 100, creme_fraiche 200
Laks med pasta og pesto | Fisk | 25 | hverdag | laks 500, pasta 400, pesto 100, cherrytomater 250, spinat 100
Laks med ris og broccoli | Fisk | 30 | hverdag | laks 600, ris 300, broccoli 500, sojasovs 30, citron 100
Ovnbagt torsk med grøntsager | Fisk | 35 | hverdag | torsk 700, squash 300, cherrytomater 250, rødløg 100, olie 30, kartofler 800
Fiskefilet med remoulade og pommes frites | Fisk | 30 | hverdag børn | fiskefilet_pane 700, pommes_frites 800, remoulade 150, citron 100, salat 200
Fiskefrikadeller (færdige) med kartofler og remoulade | Fisk | 25 | hverdag børn billig | fiskefrikadeller 600, kartofler 1000, remoulade 150, gulerødder 200
Fiskefrikadeller med rugbrød | Fisk | 15 | hverdag billig | fiskefrikadeller 500, rugbrød 400, remoulade 120, citron 50, smør 20
Rødspætte i ovn med citron og dild | Fisk | 35 | hverdag | rødspætte 700, citron 100, dild 20, smør 40, nye_kartofler 1000
Sejfilet i fad med tomat | Fisk | 35 | hverdag billig | sej 700, hakkede_tomater 400, løg 100, peberfrugt 150, ost 100, ris 300
Fiskegratin | Fisk | 50 | hverdag | torsk 600, rejer 150, mælk 400, smør 30, mel 30, ost 100, kartofler 800
Tunsalat på rugbrød | Fisk | 15 | hverdag billig | tun 300, mayonnaise 80, æg 110, rødløg 50, rugbrød 400, agurk 150
Pasta med tun og tomat | Fisk | 25 | hverdag billig | tun 300, pasta 400, hakkede_tomater 400, løg 100, hvidløg 10, parmesan 40
Rejer på franskbrød | Fisk | 15 | weekend | rejer 400, franskbrød 300, mayonnaise 80, citron 100, salat 100, dild 10
Fiskesuppe | Fisk | 40 | weekend | torsk 400, laks 300, rejer 150, porre 200, gulerødder 200, fløde 200, bouillon 1000, franskbrød 300
Moules frites | Fisk | 40 | weekend fest | muslinger 2000, løg 150, hvidløg 15, fløde 200, persille 20, pommes_frites 800
Røget laks med røræg | Fisk | 15 | weekend | røget_laks 300, æg 440, mælk 100, smør 20, purløg 15, rugbrød 300
Stjerneskud | Fisk | 30 | weekend fest | rødspætte 400, fiskefilet_pane 300, rejer 200, røget_laks 100, franskbrød 200, mayonnaise 100, salat 100, citron 100
Laksefrikadeller med kartoffelsalat | Fisk | 40 | hverdag | laks 500, æg 55, løg 80, mel 30, nye_kartofler 1000, creme_fraiche 200, dild 15
Laks i fad med porrer og fløde | Fisk | 40 | hverdag | laks 600, porre 300, madlavningsfløde 300, kartofler 1000
Grøntsagslasagne | Vegetar | 75 | hverdag vegetar | squash 300, aubergine 300, peberfrugt 200, hakkede_tomater 800, lasagneplader 250, mælk 500, smør 40, mel 40, ost 150
Linsegryde med kokos | Vegetar | 40 | hverdag billig vegetar | linser 300, kokosmælk 400, hakkede_tomater 400, løg 150, hvidløg 10, karry 10, ris 300
Grøntsagssuppe med brød | Vegetar | 40 | hverdag billig vegetar | gulerødder 400, porre 300, kartofler 400, knoldselleri 200, bouillon 1200, franskbrød 300
Tomatsuppe med pasta | Vegetar | 30 | hverdag børn billig vegetar | hakkede_tomater 800, løg 100, bouillon 600, fløde 100, pasta 200, ost 100
Spinattærte | Vegetar | 60 | hverdag vegetar | butterdej 300, spinat 400, æg 220, mælk 200, feta 150, løg 100
Porretærte | Vegetar | 60 | hverdag vegetar | butterdej 300, porre 400, æg 220, mælk 200, ost 150
Grøntsagsfrikadeller | Vegetar | 40 | hverdag vegetar | squash 300, gulerødder 200, kikærter 400, æg 55, mel 60, rasp 40, nye_kartofler 800, skyr 200
Falafel i pitabrød | Vegetar | 40 | hverdag vegetar | kikærter 800, løg 100, hvidløg 10, persille 30, mel 40, pitabrød 360, salat 150, tomater 200, skyr 200
Chili sin carne | Vegetar | 45 | hverdag vegetar billig | kidneybønner 800, hakkede_tomater 800, løg 150, peberfrugt 200, majs 150, chili 10, ris 300, creme_fraiche 150
Vegetar-tacos | Vegetar | 30 | hverdag børn vegetar | kidneybønner 400, majs 200, tacoskaller 144, salat 150, tomater 200, agurk 150, ost 150, creme_fraiche 150
Ovnbagte grøntsager med feta og couscous | Vegetar | 45 | hverdag vegetar | søde_kartofler 600, peberfrugt 200, rødløg 150, squash 300, feta 200, couscous 250, olie 40
Blomkålssuppe | Vegetar | 35 | hverdag billig vegetar | blomkål 800, kartofler 300, løg 100, bouillon 1000, fløde 100, franskbrød 300
Kartoffelporresuppe | Vegetar | 35 | hverdag billig vegetar | kartofler 800, porre 500, bouillon 1200, fløde 100, rugbrød 300
Græskarsuppe med ingefær | Vegetar | 40 | hverdag vegetar | søde_kartofler 800, løg 100, ingefær 20, kokosmælk 400, bouillon 600, franskbrød 300
Æggekage med grøntsager | Vegetar | 25 | hverdag billig vegetar | æg 440, mælk 200, kartofler 400, peberfrugt 150, tomater 200, purløg 15, rugbrød 300
Pasta med pesto og grøntsager | Vegetar | 20 | hverdag børn vegetar | pasta 400, pesto 120, broccoli 300, cherrytomater 250, parmesan 40
Risotto med svampe | Vegetar | 40 | weekend vegetar | ris 350, champignon 400, løg 100, bouillon 1200, smør 40, parmesan 80
Shakshuka | Vegetar | 30 | hverdag vegetar | hakkede_tomater 800, peberfrugt 300, løg 150, hvidløg 10, æg 330, feta 100, franskbrød 300
Tofu wok med nudler | Vegetar | 25 | hverdag vegetar | tofu 400, nudler 300, peberfrugt 200, broccoli 300, gulerødder 200, sojasovs 40, ingefær 10
Dal med naan | Vegetar | 40 | hverdag billig vegetar | linser 300, løg 150, hvidløg 10, ingefær 15, hakkede_tomater 400, kokosmælk 200, karry 10, naan 480
Pizza med grøntsager | Vegetar | 45 | weekend børn vegetar | pizzadej 600, tomatsuppe 200, ost 250, peberfrugt 150, champignon 150, rødløg 100
Ostesandwich i ovn | Vegetar | 20 | hverdag børn billig vegetar | franskbrød 400, ost_skiver 200, smør 30, tomater 200, agurk 150
Grøn salat med kikærter og feta | Vegetar | 20 | hverdag vegetar | kikærter 400, feta 200, salat 200, agurk 200, cherrytomater 250, rødløg 80, olie 30, franskbrød 200
Spaghetti bolognese | Pasta | 45 | hverdag børn billig | hakket_okse 500, løg 150, gulerødder 150, hvidløg 10, hakkede_tomater 800, tomatpuré 40, spaghetti 400, parmesan 40
Lasagne | Pasta | 90 | weekend børn | hakket_okse 500, løg 150, gulerødder 150, hakkede_tomater 800, tomatpuré 40, lasagneplader 250, mælk 500, smør 40, mel 40, ost 150
Spaghetti carbonara | Pasta | 25 | hverdag | spaghetti 400, bacon 250, æg 165, parmesan 80, fløde 100
Pasta med kødsovs i fad | Pasta | 50 | hverdag børn | hakket_okse 500, løg 100, hakkede_tomater 800, pasta 400, ost 150
Pasta med kylling og flødesovs | Pasta | 30 | hverdag børn | kyllingebryst 500, pasta 400, madlavningsfløde 300, champignon 200, spinat 100, parmesan 40
Pasta med laks og spinat | Pasta | 25 | hverdag | laks 400, pasta 400, spinat 200, madlavningsfløde 250, citron 50
Pasta med pølser og tomatsovs | Pasta | 25 | hverdag børn billig | pølser 400, pasta 400, hakkede_tomater 400, løg 100, ketchup 40
Makaroni og ost | Pasta | 30 | hverdag børn billig vegetar | pasta 400, mælk 500, smør 40, mel 40, ost 200, broccoli 300
Pasta salat med skinke | Pasta | 25 | hverdag børn | pasta 400, skinke 250, ærter 200, majs 150, creme_fraiche 200, mayonnaise 60
Cannelloni med spinat og ricotta | Pasta | 60 | weekend vegetar | lasagneplader 250, spinat 400, flødeost 250, hakkede_tomater 800, ost 150
Pasta puttanesca | Pasta | 25 | hverdag | spaghetti 400, hakkede_tomater 800, tun 150, hvidløg 10, chili 5, persille 20
Spaghetti med kødboller | Pasta | 45 | hverdag børn | hakket_svinekalv 500, æg 55, rasp 40, løg 100, spaghetti 400, hakkede_tomater 800, parmesan 40
Pasta med bacon og ærter | Pasta | 20 | hverdag børn billig | pasta 400, bacon 200, ærter 250, madlavningsfløde 250, parmesan 40
Gullasch med kartoffelmos | Supper & gryder | 120 | weekend | oksegullasch 800, løg 300, peberfrugt 200, tomatpuré 60, bouillon 500, kartofler 1000, mælk 150, smør 40
Oksegryde med rodfrugter | Supper & gryder | 150 | weekend | oksegullasch 800, gulerødder 300, pastinak 200, persillerod 200, løg 150, bouillon 600, kartofler 800
Chili con carne | Supper & gryder | 50 | hverdag billig | hakket_okse 500, kidneybønner 400, hakkede_tomater 800, løg 150, peberfrugt 200, chili 10, ris 300, creme_fraiche 150
Stroganoff | Supper & gryder | 35 | hverdag | bøf 600, champignon 250, løg 150, creme_fraiche 200, tomatpuré 30, ris 300, agurkesalat 100
Hakkebøf-gryde med paprika | Supper & gryder | 40 | hverdag billig | hakket_okse 500, peberfrugt 300, løg 150, hakkede_tomater 400, fløde 150, ris 300
Ærtesuppe med flæsk | Supper & gryder | 120 | weekend billig | ærter_gule 400, stegeflæsk 300, gulerødder 300, porre 200, kartofler 400, rugbrød 300
Klar suppe med boller | Supper & gryder | 90 | weekend børn | bouillon 1500, gulerødder 300, porre 200, hakket_svinekalv 300, mel 100, smør 40, æg 110, mælk 150
Minestrone | Supper & gryder | 45 | hverdag billig vegetar | hakkede_tomater 400, bouillon 1000, gulerødder 200, squash 200, bladselleri 100, kidneybønner 400, pasta 150, parmesan 40
Kartoffelsuppe med bacon | Supper & gryder | 40 | hverdag billig | kartofler 800, porre 300, bacon 200, bouillon 1200, fløde 100, rugbrød 300
Tomatsuppe med kødboller | Supper & gryder | 50 | hverdag børn | hakkede_tomater 800, bouillon 600, hakket_svinekalv 400, æg 55, rasp 30, ris 150
Svampesuppe | Supper & gryder | 35 | weekend vegetar | champignon 500, løg 100, bouillon 1000, fløde 200, franskbrød 300
Kyllingegryde med rodfrugter | Supper & gryder | 60 | hverdag | kyllingelår 800, gulerødder 300, pastinak 200, kartofler 600, løg 150, bouillon 500
Lammegryde med kikærter | Supper & gryder | 120 | weekend | lammekølle 800, kikærter 400, hakkede_tomater 400, løg 150, couscous 250
Gryderet med pølser og bønner | Supper & gryder | 35 | hverdag billig børn | pølser 500, kidneybønner 400, hakkede_tomater 400, løg 100, kartofler 600
Tacos | Fra hele verden | 30 | hverdag børn | hakket_okse 500, taco_krydderi 30, tacoskaller 144, salat 150, tomater 200, agurk 150, majs 150, ost 150, creme_fraiche 150
Burritos | Fra hele verden | 35 | hverdag børn | hakket_okse 500, taco_krydderi 30, tortillas 320, kidneybønner 400, ris 200, ost 150, creme_fraiche 150, salat 100
Quesadillas | Fra hele verden | 25 | hverdag børn | tortillas 320, ost 250, kyllingebryst 300, majs 150, peberfrugt 150, creme_fraiche 150
Burger med pommes frites | Fra hele verden | 40 | weekend børn | hakket_okse 600, burgerboller 480, ost_skiver 100, salat 100, tomater 200, løg 100, ketchup 80, pommes_frites 800
Hjemmelavet pizza | Fra hele verden | 60 | weekend børn | pizzadej 600, tomatsuppe 200, ost 300, skinke 150, champignon 150, peberfrugt 150
Nachos med oksekød | Fra hele verden | 30 | weekend børn | hakket_okse 400, taco_krydderi 25, majs 150, ost 200, tomater 200, avocado 300, creme_fraiche 150
Pad thai | Fra hele verden | 35 | hverdag | nudler 300, kyllingebryst 400, æg 110, rejer 150, sojasovs 40, sukker 20, citron 50, mandler 50
Nasi goreng | Fra hele verden | 30 | hverdag billig | ris 300, æg 220, kyllingebryst 300, løg 100, gulerødder 150, ærter 150, sojasovs 40
Stegte nudler med grøntsager og kylling | Fra hele verden | 25 | hverdag børn | nudler 300, kyllingebryst 400, peberfrugt 200, broccoli 200, gulerødder 150, sojasovs 40
Sushi-bowl med laks | Fra hele verden | 35 | weekend | ris 350, laks 400, avocado 300, agurk 200, gulerødder 150, sojasovs 40
Moussaka | Fra hele verden | 90 | weekend | hakket_okse 500, aubergine 600, løg 150, hakkede_tomater 400, mælk 500, smør 40, mel 40, ost 100
Gyros i pita med tzatziki | Fra hele verden | 35 | hverdag | svinekød_tern 600, pitabrød 360, skyr 300, agurk 200, hvidløg 10, tomater 200, rødløg 100, salat 100
Shawarma-tallerken | Fra hele verden | 40 | weekend | kyllingelår 700, ris 300, skyr 200, salat 150, tomater 200, agurk 150, rødløg 100
Indisk kyllingekarry med ris | Fra hele verden | 45 | hverdag | kyllingelår 700, løg 150, hvidløg 15, ingefær 15, karry 15, hakkede_tomater 400, kokosmælk 200, ris 300
Kebab-pita | Fra hele verden | 30 | hverdag børn | hakket_okse 500, pitabrød 360, salat 150, tomater 200, agurk 150, skyr 200, chili 5
Tortilla-lasagne | Fra hele verden | 50 | hverdag børn | hakket_okse 500, taco_krydderi 25, tortillas 320, hakkede_tomater 400, kidneybønner 400, ost 200, creme_fraiche 150
Chili cheese tortillas | Fra hele verden | 30 | hverdag børn | tortillas 320, hakket_okse 400, ost 200, hakkede_tomater 400, chili 5
Wienerschnitzel med kartoffelsalat | Weekend & fest | 50 | weekend fest | skinkeschnitzel 700, æg 110, rasp 120, smør 60, nye_kartofler 1000, agurk 200, citron 100
Flæskesteg sandwich | Weekend & fest | 40 | weekend | flæskesteg 600, franskbrød 400, rødkål_glas 200, mayonnaise 80, agurkesalat 100
Tapas-aften | Weekend & fest | 30 | weekend fest | spegepølse 200, lufttørret_skinke 150, ost_skiver 200, feta 150, franskbrød 400, agurk 200, cherrytomater 250, avocado 300
Brunch | Weekend & fest | 45 | weekend børn | æg 330, bacon 200, pølser 300, franskbrød 300, ost_skiver 150, skyr 300, bananer 240, appelsin 400
Smørrebrød | Weekend & fest | 45 | weekend fest | rugbrød 500, sild 200, æg 220, rejer 200, røget_laks 150, skinke 150, remoulade 80, mayonnaise 80, smør 50
Oksemørbrad med flødekartofler | Weekend & fest | 90 | fest | bøf 900, kartofler 1200, fløde 400, ost 100, grønne_bønner 400, bacon 100
Laks på fad med asparges | Weekend & fest | 45 | weekend fest | laks 800, nye_kartofler 1000, citron 100, smør 60, dild 15
Kalkun med rødkål og kartofler | Weekend & fest | 180 | fest | kalkun 1500, kartofler 1200, rødkål_glas 500, sovsekulør 40, sukker 60
Mexicansk buffet | Weekend & fest | 60 | weekend fest børn | hakket_okse 500, kyllingebryst 400, taco_krydderi 40, tortillas 320, tacoskaller 144, ost 250, salat 200, tomater 300, avocado 300, creme_fraiche 200
Raclette-aften | Weekend & fest | 45 | weekend fest | ost 600, nye_kartofler 1200, skinke 200, spegepølse 150, agurkesalat 150, champignon 200
Grill-aften med pølser og kartoffelsalat | Weekend & fest | 45 | weekend børn | pølser 800, nye_kartofler 1000, creme_fraiche 200, salat 200, tomater 200, ketchup 80
Fondue | Weekend & fest | 60 | fest | bøf 800, bouillon 1500, kartofler 800, salat 200, remoulade 100, mayonnaise 100
"""


def slug(name: str) -> str:
    s = name.lower().translate(str.maketrans({"æ": "ae", "ø": "oe", "å": "aa", "é": "e"}))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _parse() -> list[dict]:
    out, seen = [], set()
    for line in _RAW.strip().splitlines():
        name, cat, minutes, tags, items = (x.strip() for x in line.split("|"))
        assert cat in CATEGORIES, line
        tag_list = tags.split()
        assert all(t in TAGS for t in tag_list), line
        if cat == "Vegetar" and "vegetar" not in tag_list:
            tag_list.append("vegetar")
        parsed = []
        for item in items.split(","):
            key, grams = item.strip().rsplit(" ", 1)
            if int(grams) == 0:           # a marker for "and so on" - nothing to buy or count
                continue
            assert key in INGREDIENTS, (name, key)
            parsed.append((key, int(grams)))
        s = slug(name)
        assert s not in seen, name
        seen.add(s)
        out.append({"slug": s, "name": name, "category": cat, "minutes": int(minutes),
                    "tags": tag_list, "servings": 4, "items": parsed})
    return out


DISHES: list[dict] = _parse()
