# Guía Máxima de Estilo Telegráfico — IADC / OpenWells

Hoja de referencia operativa para redactar reportes diarios de intervención a pozos (*Workover*, Completamiento, ESP, *Slickline*, BOP y P&A) en inglés técnico conciso, ahorrando entre **40 % y 65 % de caracteres** sin perder precisión de ingeniería.

---

## 1. Las 4 Reglas Rápidas (Sin Perder Rigor Técnico)

1. **Arranca siempre con verbo en pasado o sigla de acción:** usa `RIH`, `POOH`, `M/U`, `B/O`, `L/D`, `R/U`, `N/U`, `Tested`, `Circ`, `Held PJSM`. Elimina rellenos como *"Realizó"*, *"Performed"*, *"Conducted"* o *"The crew"*.
2. **Reemplaza «de X hasta Y» por guion corto (`X-Y`):** cambia `from 4,252 ft to 71 ft MD` por `4,252-71 ft MD`.
3. **Agrupa elementos repetidos con `2x` o `/`:** cambia `Lower Protector and Upper Protector 540 LSBPB` por `2x 540 LSBPB seals`; cambia `Check Valve and Bleeder Valve` por `CHK/BLDR valves`.
4. **Usa solo ASCII puro al cargar a OpenWells:** escribe `3-1/2"` (no `3½”`), `Ohm` (no `Ω`), `GOhm` (no `GΩ`), `uA` (no `µA`), `C` o `F` (no `°C`/`°F`) y guiones simples `-` (no `—`) para evitar caracteres corruptos al exportar.

---

## 2. Conectores, Símbolos y Verbos de Acción

| Contracción | Inglés completo | Significado en español | Ejemplo de uso |
| :--- | :--- | :--- | :--- |
| **`w/`** | *with* | con | `POOH tbg w/ EMI scan` |
| **`w/o`** | *without* | sin | `RIH ESP w/o Y-tool` |
| **`&`** | *and* | y | `B/O & L/D 4 dbls` |
| **`@`** | *at* | a / en (profundidad, presión, hora, tasa) | `tested @ 1,000 psi` · `intake @ 10,600 ft MD` |
| **`x`** | *for* / *times* | durante (tiempo) / multiplicador | `1,000 psi x 10 min` · `2x 3/8" cap` |
| **`#`** | *lb/ft (ppf)* / *number* | libras por pie (peso nominal) / número | `3-1/2" 9.3# N-80` · `BHA #1` · `#2 AWG` |
| **`~`** | *approximately* | aproximadamente | `~67 stds rem` |
| **`/`** | *per* / *and* / *or* | por / y / entre | `1 OC+1 MJ/jt` · `350/1,000 psi` |
| **`R/U`** / **`R/D`** | *Rigged Up / Rigged Down* | armó / desarmó (equipo o unidad) | `R/U 0.125" IPS SL` · `R/D SL` |
| **`R/M`** | *Rig Move* | movilización / traslado de taladro | `R/M 4/4 loads (100%)` |
| **`M/U`** / **`B/O`** | *Made Up / Broke Out* | acopló-enroscó / quebró-desenroscó | `M/U BHA #1` · `B/O 4 dbls` |
| **`P/U`** / **`L/D`** | *Picked Up / Laid Down* | levantó / acostó (en *pipe racks*) | `P/U & torqued head` · `L/D BHA` |
| **`N/U`** / **`N/D`** | *Nippled Up / Nippled Down* | instaló / desmontó (BOP o árbol) | `N/D tree & N/U 11" 5 kpsi BOP` |
| **`RIH`** / **`POOH`** | *Ran In Hole / Pulled Out Of Hole* | bajó a pozo / sacó de pozo | `POOH 4,252-71 ft MD` |
| **`Cont`** | *Continue / Continued* | continuar / continuó | `Cont RIH SLB ESP` |
| **`Circ`** / **`Fwd circ`** | *Circulated / Forward circulation* | circuló / circulación en directa | `Fwd circ 20 bbl 8.4 ppg KCl` |
| **`Rev circ`** | *Reverse circulation* | circulación en reversa | `Rev circ 35 bbl 8.4 ppg brine` |
| **`Inst`** / **`Insp`** | *Installed / Inspected* | instaló / inspeccionó | `Inst 60 CC protectors` · `Insp line` |
| **`Held PJSM`** | *Held Pre-Job Safety Meeting* | realizó charla preoperacional | `Held PJSM for ESP M/U` |
| **`Staged`** | *Staged & prepped* | acercó y alistó en locación | `Staged SLB ESP for crane` |
| **`Tallied`** | *Tallied / measured* | midió y registró en *tally* | `Tallied 30 stds in derrick` |
| **`Tagged`** | *Tagged (TOC / PBTD / fish)* | tocó fondo / tope de cemento | `Tagged TOC @ 5,420 ft w/ 12 klb` |

---

## 3. Abreviaturas de Tubería, BHA, ESP, Slickline y BOP

### A. Tubería, BHA y Manejo en Torre
| Contracción | Inglés completo | Significado en español |
| :--- | :--- | :--- |
| **`tbg`** / **`csg`** | *tubing / casing* | tubería de producción / revestidor |
| **`jt`** / **`jts`** | *joint / joints* | junta / juntas (tubos) |
| **`std`** / **`stds`** | *stand / stands* | parada / paradas (dobles o triples) |
| **`sgl`** / **`sgls`** | *single / singles* | sencillo / sencillos |
| **`dbl`** / **`dbls`** | *double / doubles* | doble / dobles |
| **`pup`** / **`XO`** | *pup joint / crossover* | tubo corto (*pup*) / reducción (*crossover*) |
| **`EUE`** / **`EU`** / **`8RD`** | *External Upset End / 8 Round* | rosca exterior recalcada / 8 hilos redondos |
| **`BHA`** | *Bottom Hole Assembly* | ensamblaje de fondo |
| **`WLA`** | *Wellhead / Latch Anchor* | ancla de enganche |
| **`EMI`** | *Electromagnetic Inspection* | escaneo electromagnético en boca de pozo |
| **`derrick`** / **`sub`** | *derrick / substructure* | torre / subestructura |

### B. Equipo ESP y Accesorios de Completamiento
| Contracción | Inglés completo | Significado en español |
| :--- | :--- | :--- |
| **`ESP`** | *Electrical Submersible Pump* | bomba electrosumergible |
| **`disch`** / **`cent`** | *discharge / centralizer* | descarga / centralizador |
| **`stg`** | *stage / stages* | etapa / etapas (bomba) |
| **`Lwr`** / **`Upr`** | *Lower / Upper* | inferior / superior |
| **`cbl`** / **`cap`** | *cable / capillary line* | cable de potencia / línea capilar |
| **`MLE`** | *Motor Lead Extension* | cable plano de extensión del motor |
| **`CC`** / **`OC`** / **`MJ`** | *Cross-Coupling / Over-Coupling / Mid-Joint* | protector de cable / sobre acople / mitad de junta |
| **`CHK`** / **`BLDR`** / **`SV`** | *Check Valve / Bleeder Valve / Standing Valve* | válvula cheque / válvula de drenaje-purga / válvula de pie |
| **`SS`** / **`SSD`** | *Sliding Sleeve / Sliding Side Door* | camisa de circulación deslizante |
| **`Y-tool`** | *Bypass Y-Tool* | herramienta *bypass* tipo Y |
| **`pothead`** / **`splice`** | *pothead / cable splice* | conector de motor / empalme de cable |

### C. Slickline, Wireline, BOP y P&A
| Contracción | Inglés completo | Significado en español |
| :--- | :--- | :--- |
| **`SL`** / **`WL`** / **`CTU`** | *Slickline / Wireline / Coiled Tubing Unit* | línea de acero / cable eléctrico / tubería continua |
| **`PCE`** | *Pressure Control Equipment* | equipo de control de presión (lubricador, WL-BOP, *stuffing box*) |
| **`F/N`** | *Fishing Neck* | cuello de pesca (siempre OD, nunca longitud) |
| **`IPS`** / **`EIPS`** | *Improved / Extra Improved Plow Steel* | acero al carbono para alambre *slickline* (API 9A) |
| **`BOP`** / **`THS`** / **`HCR`** | *Blowout Preventer / Tubing Head Spool / Hydraulic Choke* | preventora / carrete cabezal / válvula hidráulica de choque |
| **`TIW`** / **`IBOP`** | *Texas Iron Works safety valve / Inside BOP* | válvula de seguridad de tubería / BOP interno |
| **`HMBP`** / **`CIBP`** | *Hydro-Mechanical / Cast Iron Bridge Plug* | tapón puente hidromecánico / de hierro fundido |
| **`TOC`** / **`BOC`** / **`WOC`** | *Top of Cement / Bottom of Cement / Waiting On Cement* | tope de cemento / base de cemento / espera de fraguado |

---

## 4. Mediciones, Pesos, Pruebas y Estado

| Contracción | Inglés completo | Significado en español |
| :--- | :--- | :--- |
| **`PUW`** / **`SW`** / **`SOW`** | *Pick-Up / Static / Slack-Off Weight* | peso subiendo / estático (neutro) / bajando |
| **`ROTW`** / **`WOB`** | *Rotating Weight / Weight On Bit* | peso rotando / peso sobre broca o fresa |
| **`klb`** / **`lb`** | *1,000 pounds / pounds* | miles de libras (tubería) / libras (*slickline*) |
| **`kpsi`** / **`psi`** | *1,000 psi / pounds per square inch* | miles de psi (rating BOP/árbol) / psi |
| **`MD`** / **`TVD`** / **`TD`** | *Measured / True Vertical / Total Depth* | profundidad medida / vertical verdadera / total |
| **`OD`** / **`ID`** | *Outer Diameter / Inner Diameter* | diámetro externo / diámetro interno |
| **`Len`** / **`Wt`** / **`Cap`** | *Length / Weight / Capacity* | longitud / peso / capacidad interna (`bbl/ft`) |
| **`cum`** / **`rem`** / **`tot`** | *cumulative / remaining / total* | acumulado / restante / total |
| **`ea`** / **`avg`** / **`sec`** | *each / average / section* | cada uno / promedio / tramo o sección |
| **`min`** (`m`) / **`hr`** | *minutes / hours* | minutos (`10m` solo si falta espacio) / horas |
| **`bpm`** / **`bbl`** / **`ppg`** | *barrels per min / barrels / pounds per gallon* | barriles por minuto / barriles / libras por galón |
| **`dmg`** / **`rep`** / **`calc`** | *damaged / reported / calculated* | dañado / reportado / calculado |
| **`OK`** / **`[TBC]`** | *Satisfactory / To Be Confirmed* | prueba satisfactoria / dato por confirmar |
| **`F-T`** / **`F-F`** | *Phase-to-Ground / Phase-to-Phase* | aislamiento fase-tierra (`GOhm`/`MOhm`) / resistencia fase-fase (`Ohm`) |
| **`DAR`** / **`PI`** | *Dielectric Absorption Ratio / Polarization Index* | relación de absorción dieléctrica / índice de polarización |
| **`PIP`** / **`PD`** | *Pump Intake Pressure / Pump Discharge Pressure* | presión de admisión / presión de descarga |
| **`TI`** / **`TM`** / **`VBX`** | *Intake Temp / Motor Temp / Vibration X-axis* | temp. de admisión / temp. de motor / vibración |
| **`CLP`** | *Current Leakage Passive* | corriente de fuga pasiva del sensor Phoenix (`mA`) |
| **`THP`** / **`CHP`** | *Tubing Head Pressure / Casing Head Pressure* | presión en cabeza de tubería / presión en anular (casing) |

---

## 5. Frases Completas vs. Forma Resumida (Antes y Después)

### A. Cabezal, BOP, Rig-Up y Seguridad
| Frase completa (antes) | Forma resumida IADC / OpenWells (después) | Ahorro |
| :--- | :--- | :---: |
| *Realizó charla preoperacional y de seguridad con el personal de Independence, Meridian, Sabana ALS y SLB para el acople del equipo ESP.* | `Held PJSM for SLB ESP M/U (Independence, Meridian, Sabana ALS, SLB).` | **50 %** |
| *Desmontó árbol de producción de 11" 5,000 psi, instaló stack de BOP y probó a baja 300 psi y alta 3,000 psi por 10 minutos cada una con carta Barton satisfactoria.* | `N/D 11" 5 kpsi tree, N/U BOP stack & tested 300/3,000 psi x 10 min ea (Barton chart OK).` | **47 %** |
| *Inspeccionó diámetro de cable de perforación en 3 puntos (0.9730, 0.9755 y 0.9965 pulgadas) y probó Twin Stop (100/2 ft) y Crown-O-Matic (100 ft) funcionando bien.* | `Insp drilling line OD (0.9730/0.9755/0.9965 in) & tested Twin Stop (100/2 ft) / Crown-O-Matic (100 ft), OK.` | **36 %** |
| *Colgó polea guía de cable ESP en mesa de trabajo, instaló cuñas neumáticas y midió 30 paradas de tubería 3-1/2" 9.3 lb/ft EU N-80 en la torre.* | `Hung ESP cable sheave, set pneumatic slips & tallied 30 stds 3-1/2" 9.3# EU N-80 in derrick.` | **35 %** |

### B. Viaje de Tubería (POOH / RIH), Lavado e Inspección EMI
| Frase completa (antes) | Forma resumida IADC / OpenWells (después) | Ahorro |
| :--- | :--- | :---: |
| *Bombeó 20 barriles de salmuera de 8.4 ppg en circulación directa por tubería para lavar y limpiar internamente la sarta.* | `Fwd circ 20 bbl 8.4 ppg brine down tbg to flush/clean internally.` | **46 %** |
| *Sacó tubería de producción 3-1/2" 9.3 lb/ft N-80 con escaneo EMI en boca de pozo desde 4,252 ft hasta 71 ft (386 de 387 juntas, 99 % de avance) y acostó el BHA de anclaje en buen estado.* | `POOH 3-1/2" 9.3# N-80 tbg w/ EMI 4,252-71 ft (386/387 jts, 99%) & L/D anchor latch BHA OK.` | **52 %** |
| *Desenroscó y acostó 4 dobles de tubería de 3-1/2" EU de la torre debido a daños mecánicos en las roscas de los pines.* | `B/O & L/D 4 dbls 3-1/2" EU tbg from derrick (pin thread dmg).` | **48 %** |
| *Sacó tubería en sencillos desde 2,112 ft hasta 723 ft (45 juntas, 10 juntas por hora, peso subiendo 12 klb), llenando 2 barriles de KCl 8.4 ppg cada 20 juntas.* | `POOH sgls 2,112-723 ft MD (45 jts, 10 jts/hr, PUW 12 klb); filled 2 bbl 8.4 ppg KCl/20 jts.` | **43 %** |

### C. Slickline (SL) y Calibración de Pozo
| Frase completa (antes) | Forma resumida IADC / OpenWells (después) | Ahorro |
| :--- | :--- | :---: |
| *Realizó R/U de la unidad de Slickline con alambre 0.125" IPS y armó BHA #1 con cortador de parafina de 7.25" (27.74 ft, 180 lb; prueba de torsión 18.5 giros aceptable).* | `R/U 0.125" IPS SL & M/U BHA #1 (7.25" cutter, 27.74 ft, 180 lb; 18.5 twists OK).` | **52 %** |
| *Bajó y sacó BHA #1 con cortador de 7.25" hasta 10,800 ft MD realizando pruebas de tensión (PUW 500 lb, SW 310 lb, SOW 200 lb en 10,800 ft); pozo calibrado sin novedad.* | `RIH/POOH BHA #1 (7.25" cutter) to 10,800 ft MD (PUW/SW/SOW 500/310/200 lb @10,800 ft); calibrated OK.` | **40 %** |
| *Realizó desarme de la unidad de Slickline y esta se retiró de la locación.* | `R/D SL unit & demobilized from loc.` | **52 %** |

### D. Acople de Equipo ESP, Pruebas de Válvulas y Bajada
| Frase completa (antes) | Forma resumida IADC / OpenWells (después) | Ahorro |
| :--- | :--- | :---: |
| *Levantó y torqueó cabeza de descarga y centralizador en primera junta 3-1/2" EUE; personal de SLB realizó prueba de ajuste de protector de cable.* | `P/U & torqued disch head/cent on 1st 3-1/2" EUE jt; SLB cable protector fit test OK.` | **42 %** |
| *Armó equipo ESP de Schlumberger (72.00 ft, nuevo): centralizador 5.9", sensor Phoenix XT150, motor Maximus 562 (263 HP, 2,601 V, 61.1 A), 2 protectores 540 LSBPB, intake VGSA y 2 bombas S2000N de 76 etapas (152 etapas totales).* | `M/U SLB ESP (72.00 ft, NEW): 5.9" cent, XT150 sensor, Maximus 562 (263 HP/2,601 V/61.1 A), 2x 540 LSBPB seals, VGSA intake & 2x S2000N 76-stg pumps (152 stg tot).` | **29 %** |
| *Realizó pruebas de integridad contra la válvula cheque a 350 psi y 1,000 psi manteniendo cada presión durante 10 minutos; ambas pruebas fueron satisfactorias.* | `Integrity-tested CHK valve @ 350 & 1,000 psi x 10 min ea, OK.` | **61 %** |
| *Bajó completamiento ESP SLB con tubería 3-1/2" 9.3 lb/ft EU N-80 con cable #2 y líneas capilares duales de 3/8" (1 over-coupling y 1 mid-joint por junta) desde 1,113.05 ft hasta 2,534.92 ft MD (38 paradas / 76 de 336 juntas, 23 %, 4.2 std/hr, peso bajando 42 klb).* | `RIH SLB ESP on 3-1/2" 9.3# EU N-80 w/ #2 cbl + 2x3/8" cap (1 OC+1 MJ/jt) 1,113.05-2,534.92 ft MD (38 stds / 76/336 jts, 23%, 4.2 std/hr, SOW 42 klb).` | **43 %** |

### E. Monitoreo Eléctrico (TERO / Megger), Empalmes y Lookahead
| Frase completa (antes) | Forma resumida IADC / OpenWells (después) | Ahorro |
| :--- | :--- | :---: |
| *Medidas eléctricas Tero Solutions en parada 38 (profundidad 2,535 ft): fase-tierra 1.9 GOhm, fase-fase 3.68 Ohm, DAR 1.52, IP 2.71, PIP 14.5 psi, PD 39.1 psi.* | `Tero Stand 38 (@2,535 ft): FT 1.9 GOhm, FF 3.68 Ohm, DAR 1.52, PI 2.71, PIP/PD 14.5/39.1 psi.` | **40 %** |
| *Continuar bajando el equipo ESP SLB con tubería 3-1/2" 9.3 lb/ft EU N-80 instalando 1 over-coupling y 1 mid-joint por junta y megando con Tero Solutions desde 2,535 ft hasta 6,700 ft MD (~67 paradas).* | `Cont RIH SLB ESP on 3-1/2" 9.3# EU N-80 (1 OC+1 MJ/jt, Tero Megger) 2,535-6,700 ft MD (~67 stds).` | **51 %** |
| *Ejecutar empalme cable-cable #2 AWG con pruebas Megger y de capilares duales de 3/8" y continuar bajando hasta asentar el intake en 10,600 ft MD (~10,639 ft profundidad total).* | `Perform #2 cbl splice w/ Megger & 2x3/8" cap test; cont RIH to land intake @ 10,600 ft MD (~10,639 ft TD).` | **41 %** |

### F. P&A, Cementación y Control de Pozo
| Frase completa (antes) | Forma resumida IADC / OpenWells (después) | Ahorro |
| :--- | :--- | :---: |
| *Asentó tapón puente hidromecánico (HMBP) a 5,600 ft MD con 3,200 psi, liberó sarta con 12 vueltas a la derecha y probó a 1,000 psi por 15 minutos con carta Barton satisfactoria.* | `Set HMBP @ 5,600 ft MD w/ 3,200 psi; released w/ 12 RH turns & tested 1,000 psi x 15 min (Barton OK).` | **43 %** |
| *Bombeó tapón balanceado de cemento Clase G de 15.8 ppg desde 5,600 ft hasta 5,400 ft MD, esperó 12 horas de fraguado y tocó tope de cemento con 12 klb.* | `Spotted 15.8 ppg Class G balanced plug 5,600-5,400 ft MD; WOC 12 hr & tagged TOC w/ 12 klb.` | **40 %** |

---

## 6. Errores Comunes a Evitar (No Usar)

| Error frecuente | Corrección estándar IADC / OpenWells | Motivo |
| :--- | :--- | :--- |
| `SWU` / `SWD` | **`PUW`** / **`SOW`** | Nomenclatura estándar SPE/IADC (*Pick-Up / Slack-Off Weight*). |
| `direct circulation` | **`forward circulation`** (`Fwd circ`) | Traducción literal del español; término estándar es *forward*. |
| `5 klb BOP` / `5 klb tree` | **`5 kpsi BOP`** / **`5 kpsi tree`** | `klb` es fuerza/peso; el rating de presión es siempre `kpsi`. |
| `electromagnetic die` | **`wellhead EMI scan`** | Traducción literal de «dado electromagnético». |
| `Van 38 Std` / `junta #2` | **`38 stds`** / **`Jt #2`** | Eliminar palabras en español dentro de reportes en inglés. |
| `0:00` al final del día | **`24:00`** | Evita confusión de cierre de jornada de `24.0 hr`. |