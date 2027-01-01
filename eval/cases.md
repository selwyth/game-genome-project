# Classifier eval cases

29 verified games. Gold = human-assigned tags from gamelist_export_2026-12-30.csv. PDFs live in eval/rulebooks/ (gitignored).

Text = characters pdfplumber extracts. **long** = over 40,000 characters (what the app used to cut off at; it now sends the whole rulebook). **no-text** = scanned/image PDFs, which the app rejects.

| id | game | format | pages | text chars | bucket | gold genres | gold mechanisms |
|---|---|---|---|---|---|---|---|
| c01 | Bang! | IPI-H (Hidden Teams) | 12 | 25,612 | short | Deduction (Signaling) | Automatic Hand Refill; Take-That |
| c02 | Dead of Winter: A Crossroads Game | IPI-H (Hidden Teams) | 20 | 72,776 | long | Character Development; Contract Fulfillment | Encounter; Deck Seeding |
| c03 | Gears of War: The Board Game | IIP (Cooperative) | 32 | 80,967 | long | Risk Management; Character Development | Encounter; Multi-Choice Cards; Cards as Health |
| c04 | Pandemic: On the Brink | IIP (Cooperative) | 8 | 55,741 | long | Melding; Attrition; Deduction (Cat/Mouse) | Multi-Choice Cards; Action Points; Advance Warning |
| c05 | Hanabi | IIP-C (Coordinative) | 2 | 83 | no-text | Deduction (Signaling) | Binary Choice; Translation/Interpretation |
| c06 | Tichu | IPI (Teams/Partnerships) | 4 | 19,334 | short | Shedding; Trick Scoring | Climbing; Betting (Prediction) |
| c07 | Bughouse Chess | IPI (Teams/Partnerships) | 19 | 29,646 | short | Capture | Spatial Movement (Choice); Spatial Placement (No Rotation, Unrestricted) |
| c08 | Catch Phrase | IPI (Teams/Partnerships) | 2 | 0 | no-text | Psychological | Guessing; Creative |
| c09 | Cosmic Encounter | PPI (Shared Victory) | 16 | 48,418 | long | Negotiation (Diplomacy) | Deal-Making Phase; Simultaneous Action Selection; Call for Support |
| c10 | Brass: Lancashire | PII (Competitive) | 7 | 38,667 | short | Payment Timing; Network Building; Collusion | Action Points; Supply and Demand; Variable Turn Order; Automatic Hand Refill; Loans (Money) |
| c11 | Can't Stop | PII (Competitive) | 4 | 6,874 | short | Risk Management; Objectives Race | 3 Dice Attempts; Movement/Action Dice |
| c12 | Domaine | PII (Competitive) | 4 | 0 | no-text | Area Enclosure; Area Influence | Spatial Placement (No Rotation, Localized); Discard Pool; Automatic Hand Refill; Tile Drafting |
| c13 | For Sale | PII (Competitive) | 8 | 6,388 | short | Risk Valuation | Open Auction; Blind Bidding; Action Choice Timing; Speculation (VPs) |
| c14 | Glory to Rome | PII (Competitive) | 18 | 84,703 | long | Efficiency Engine | Cards as Cost; Lead-Follow |
| c15 | Hegemony: Lead Your Class to Victory | PII (Competitive) | 40 | 162,513 | long | Area Majority; Efficiency Engine | Supply and Demand; Multi-Choice Cards |
| c16 | Here I Stand (500th Anniversary Edition) | PII (Competitive) | 44 | 239,253 | long | Territorial Conquest | Multi-Choice Cards; Action Points; Deal-Making Phase; Emergent Alliances |
| c17 | Imperial 2030 | PII (Competitive) | 16 | 42,146 | long | Collusion; Territorial Conquest | Action Choice Cycling; Activation Points; Spatial Movement (Single); Speculation (VPs) |
| c18 | King of Tokyo | PII (Competitive) | 8 | 13,959 | short | Character Development; Risk Management | 3 Dice Attempts |
| c19 | Quartermaster General: East Front | PII (Competitive) | 24 | 43,093 | long | Tactical War | Multi-Choice Cards; Automatic Hand Refill; Supply |
| c20 | Quartermaster General: South Front | PII (Competitive) | 28 | 62,023 | long | Tactical War | Multi-Choice Cards; Automatic Hand Refill; Supply |
| c21 | Revolution: The Dutch Revolt 1568-1648 | PII (Competitive) | 17 | 61,726 | long | Negotiation (Diplomacy); Area Majority | Spatial Placement (No Rotation, Localized); Variable Turn Order; Upkeep |
| c22 | Small World | PII (Competitive) | 7 | 34,122 | short | Territorial Conquest | Supply Track; Binary Choice; Tile Drafting; Placement Points |
| c23 | StarCraft: The Board Game | PII (Competitive) | 48 | 164,360 | long | Territorial Conquest | Deck Management; Simultaneous Orders; Lane Battler; Waypoint Movement |
| c24 | Star Wars: Rebellion | PII (Competitive) | 20 | 60,979 | long | Territorial Conquest; Deduction (Elimination); Contract Fulfillment | Simultaneous Orders; Waypoint Movement |
| c25 | Through the Desert | PII (Competitive) | 4 | 7,835 | short | Network Building; Area Enclosure; Connection | Spatial Placement (No Rotation, Localized) |
| c26 | Virgin Queen | PII (Competitive) | 44 | 250,048 | long | Territorial Conquest | Multi-Choice Cards; Action Points; Deal-Making Phase; Emergent Alliances |
| c27 | Votes for Women | PII (Competitive) | 12 | 43,485 | long | Territorial Conquest; Payment Timing | Multi-Choice Cards; Spatial Placement (No Rotation, Localized) |
| c28 | Weimar: The Fight for Democracy | PII (Competitive) | 27 | 89,436 | long | Area Majority | Multi-Choice Cards; Action Points |
| c29 | World Order | PII (Competitive) | 24 | 55,600 | long | Area Majority; Efficiency Engine | Deck Management; Multi-Choice Cards; Tile Drafting; Variable Turn Order |

Gold tags not in taxonomy.yaml: c09 ['Call for Support']

## Files not used

| file | why |
|---|---|
| AIT_Rules_Oct_6_26.pdf | An Infamous Traffic is not in the game list |
| ARTG031-QuartermasterGeneral-WestFront… | West Front is not in the game list |
| Battlefields_of_the_Napoleonic_Wars_Rulebook.pdf | not in the game list |
| BrotherhoodUnity_rulebook.pdf | not in the game list |
| Skybirds Rulebook.pdf | not in the game list |
| sc_bw_rules.pdf | Brood War expansion; no separate entry |
| WOTR101-WarOfTheRingCardGame… | the card game; list only has the board game |
| HANAMI…jpg | image, not a PDF; Hanami not in the list |
| Rebellion - FAQ.pdf, Rebellion - Rules Reference.pdf | used Learn to Play (one upload per game) |
| Weimar_Playbook_EN_web.pdf | used Rules Part 2 (one upload per game) |
