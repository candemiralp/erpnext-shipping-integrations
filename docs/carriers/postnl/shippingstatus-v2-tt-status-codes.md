# T&T status codes (Shippingstatus v2)

Source: PostNL developer portal bundle, `api-v2/reference-data/t-t-status-codes.md`, tables converted to Markdown.

## Status codes

| Status code | Phase | Description NL | Description EN |
|---|---|---|---|
| 1 | 1, Collectie | Zending voorgemeld | Shipment pre-alerted |
| 2 | 1, Collectie | Zending in ontvangst genomen | Shipment accepted |
| 3 | 1, Collectie | Zending afgehaald | Shipment collected |
| 4 | 1, Collectie | Zending niet afgehaald | Shipment not collected |
| 13 | 1, Collectie | Voorgemeld: nog niet aangenomen | Pre-alerted shipment |
| 14 | 1, Collectie | Voorgemeld: definitief niet aangenomen | Shipment pre-alerted |
| 15 | 1, Collectie | Manco collectie | Missing collection |
| 18 | 1, Collectie | Definitief manco | Definitely missing |
| 19 | 1, Collectie | Zending afgekeurd | Shipment rejected |
| 5 | 2, Sortering | Zending gesorteerd | Shipment sorted |
| 6 | 2, Sortering | Zending niet gesorteerd | Shipment not sorted |
| 16 | 2, Sortering | Manco sortering | Missing in sorting |
| 21 | 2, Sortering | Zending in voorraad | Shipment in storage |
| 7 | 3, Distributie | Zending in distributieproces | Shipment out for delivery |
| 8 | 3, Distributie | Zending niet afgeleverd | Shipment not delivered |
| 9 | 3, Distributie | Zending bij douane | Shipment at customs |
| 17 | 3, Distributie | Manco distributie | Missing in distribution |
| 20 | 3, Distributie | Zending in inklaringsproces | Shipment in clearance process |
| 11 | 4, Afgeleverd | Zending afgeleverd | Shipment delivered |
| 12 | 4, Afgeleverd | Zending beschikbaar op afhaallocatie | Shipment at pick-up location |
| 22 | 4, Afgeleverd | Zending afgehaald van Postkantoor | Shipment picked up from post office |
| 23 | 4, Afgeleverd | Afhaalopdracht gecollecteerd | Parcel collected |
| 99 | 99, Niet van toepassing | Niet van toepassing | Not applicable |

## Event codes

| Event | Description NL ext | Description EN ext | Status option |
|---|---|---|---|
| A01 | Pakket is nog niet door PostNL ontvangen of verwerkt | Shipment expected, but not yet arrived at PostNL | 01, Zending voorgemeld |
| A10 | Verzender heeft retourlabel gegenereerd | Sender has generated return label | 01, Zending voorgemeld |
| A71 | Zending aangemeld | Shipment registered | 01, Zending voorgemeld |
| F01 | Afhaalzending wordt opgehaald | Pick-up shipment will be collected | 01, Zending voorgemeld |
| J93 | Voorgemelde zending gedeeltelijk niet aangetroffen | Pre-alerted shipment partially not found | 01, Zending voorgemeld |
| M03 | Geldigheidsduur label verstreken | Period of validity label expired | 01, Zending voorgemeld |
| X80 | Afhaalopdracht ontvangen | Collection order received | 01, Zending voorgemeld |
| X81 | Retourzending ontvangen in land van bestemming | Return shipment received in country of destination | 01, Zending voorgemeld |
| B01 | Zending is ontvangen door PostNL | Shipment received by PostNL | 02, Zending in ontvangst genomen |
| X40 | Zending ontvangen op PostNL-punt | Shipment received at PostNL outlet | 02, Zending in ontvangst genomen |
| B04 | Zending is afgehaald door PostNL | Shipment collected by PostNL | 03, Zending afgehaald |
| Z80 | Yes! Je zending is opgehaald bij een ophaalpunt | Yes! Your shipment has been picked up at a collection point | 03, Zending afgehaald |
| D02 | Zending niet afgehaald, adres onjuist | Shipment not collected; incorrect address | 04, Zending niet afgehaald |
| D03 | Afhaalzending niet opgehaald, niemand op adres aanwezig | Collection shipment not collected, no one present at address | 04, Zending niet afgehaald |
| D04 | Zending niet opgehaald, onjuist adres | Shipment not collected; incorrect address | 04, Zending niet afgehaald |
| D05 | Er was geen zending om af te halen | There was no shipment to collect | 04, Zending niet afgehaald |
| D06 | Afhaalzending niet opgehaald, zending geen (correct) label | Collection shipment not collected, shipment incorrectly/not labelled | 04, Zending niet afgehaald |
| D07 | Afhaalzending niet opgehaald, zending niet goed verpakt | Collection shipment not collected, shipment not properly packed | 04, Zending niet afgehaald |
| D09 | Afhaalzending niet opgehaald, geen gehoor | Collection shipment not collected, no answer | 04, Zending niet afgehaald |
| D40 | Afhaalzending niet opgehaald | Collection shipment not collected | 04, Zending niet afgehaald |
| D41 | Afhaalopdracht geannuleerd | Pick-up order cancelled | 04, Zending niet afgehaald |
| H31 | Verzender heeft de zendingsopdracht geannuleerd | Sender has cancelled the shipment order | 04, Zending niet afgehaald |
| X42 | Zending geweigerd bij PostNL-punt, te groot/te zwaar | Shipment refused at PostNL outlet, too large/too heavy | 04, Zending niet afgehaald |
| X43 | Zending geweigerd bij PostNL-punt, niet goed verpakt | Shipment refused at PostNL outlet, insufficient packaging | 04, Zending niet afgehaald |
| Y80 | We hebben je gemist, we komen nog een keer | We missed you; we’ll try again | 04, Zending niet afgehaald |
| Y81 | Afhaalopdracht mislukt, geen nieuwe poging | Pick-up order unsuccessful, no new attempt | 04, Zending niet afgehaald |
| A08 | Keuze van ontvanger: bezorgen bij buren | Recipient’s choice: deliver to neighbour | 05, Zending gesorteerd |
| A09 | Keuze van ontvanger: bezorgen op afhaallocatie | Recipient’s choice: deliver to pick-up location | 05, Zending gesorteerd |
| A11 | Keuze van ontvanger: bezorgen bij willekeurige buren | Recipient’s choice: deliver to random neighbour | 05, Zending gesorteerd |
| A12 | Keuze van ontvanger: bezorgen op andere dag | Recipient’s choice: deliver on a different day | 05, Zending gesorteerd |
| A13 | Keuze van ontvanger: bezorgen in een ander dagdeel | Recipient’s choice: deliver on a different part of the day | 05, Zending gesorteerd |
| A27 | Zending wordt afgeleverd bij de pakketautomaat | Shipment will be delivered to the parcel locker | 05, Zending gesorteerd |
| A28 | Vanaf 09.00 uur af te halen bij PostNL-punt | To be collected at PostNL outlet from 9:00am | 05, Zending gesorteerd |
| A29 | Zending wordt afgeleverd in de avond op een ander adres | Shipment will be delivered in the evening to another address | 05, Zending gesorteerd |
| A30 | Zending wordt afgeleverd op een ander adres | Shipment will be delivered to a different address | 05, Zending gesorteerd |
| A31 | Zending wordt afgeleverd in de avond bij buren | Shipment will be delivered in the evening to a neighbour | 05, Zending gesorteerd |
| A32 | Zending wordt bezorgd in de avond op een andere dag | Shipment will be delivered in the evening on another day | 05, Zending gesorteerd |
| A34 | Bezorging gewijzigd naar een PostNL-punt | Delivery changed to a PostNL outlet | 05, Zending gesorteerd |
| A35 | Bezorging gewijzigd naar een andere dag | Delivery changed to another day | 05, Zending gesorteerd |
| A42 | De bezorgdatum van de zending is aangepast | Delivery date of shipment changed | 05, Zending gesorteerd |
| A43 | E-mail is verzonden met uitnodiging voor 2de bezorgpoging | E-mail with invitation for 2nd delivery attempt sent | 05, Zending gesorteerd |
| A99 | Zending wordt bezorgd op PostNL-punt | Shipment will be delivered to a PostNL outlet | 05, Zending gesorteerd |
| J01 | Zending is gesorteerd | Shipment has been sorted | 05, Zending gesorteerd |
| J06 | Zending gesorteerd in sorteercentrum | Shipment sorted in sorting centre | 05, Zending gesorteerd |
| J07 | Gesloten: aflevering uitgesteld tot volgende werkdag | Closed: delivery postponed until the following working day | 05, Zending gesorteerd |
| J09 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| J10 | Zending is gesorteerd | Shipment has been sorted | 05, Zending gesorteerd |
| J14 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| J16 | Bezorgadres onbereikbaar, nieuwe poging volgt | Delivery address inaccessible, new attempt to follow | 05, Zending gesorteerd |
| J17 | Aflevering uitgesteld i.v.m. gesloten verklaring | Delivery postponed due to ‘closed’ notification | 05, Zending gesorteerd |
| J22 | Uitstel van aflevering vanwege incomplete multicollozending | Delivery postponed because of incomplete multi-parcel shipment | 05, Zending gesorteerd |
| J24 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| J26 | Aflevering uitgesteld tot volgende werkdag | Delivery postponed until the following working day | 05, Zending gesorteerd |
| J27 | Zending gesorteerd door depot | Shipment sorted by the depot | 05, Zending gesorteerd |
| J28 | Vanwege formaat wordt zending bezorgd door PostNL Extra@Home | Due to size, shipment will be delivered by PostNL Extra@Home | 05, Zending gesorteerd |
| J33 | Herstelprocedure ivm onjuiste adressering | Recovery procedure for incorrect address | 05, Zending gesorteerd |
| J36 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| J61 | Zending is gesorteerd | Shipment has been sorted | 05, Zending gesorteerd |
| J90 | Zending wordt geleverd op een aangegeven gewenste datum | Shipment will be delivered on an indicated desired date | 05, Zending gesorteerd |
| Q12 | Pakket verzonden naar land van bestemming | Shipment sent to country of destination | 05, Zending gesorteerd |
| Q13 | Pakket op transport gezet | Parcel placed on transport | 05, Zending gesorteerd |
| R01 | Zending is gesorteerd | Shipment has been sorted | 05, Zending gesorteerd |
| R06 | Zending is geannuleerd; neem contact op met de afzender | Shipment has been cancelled. Please contact the sender | 05, Zending gesorteerd |
| X01 | Goed nieuws! Je zending is de grens over | Good news! Your parcel has crossed the border | 05, Zending gesorteerd |
| X02 | Yes! Je zending is aangekomen in het land van bestemming | Yes! Your shipment has arrived in the destination country | 05, Zending gesorteerd |
| X07 | Zending is gesorteerd in land van bestemming | Shipment sorted in country of destination | 05, Zending gesorteerd |
| X08 | Je zending ligt op een sorteercentrum in land van bestemming | Your parcel's at a sorting centre in the destination country | 05, Zending gesorteerd |
| X11 | Antwoord met informatie voor import aangifte ontvangen | Answer received with information for import declaration | 05, Zending gesorteerd |
| X14 | Zending in sorteercentrum in land van bestemming | Shipment in sorting centre in country of destination | 05, Zending gesorteerd |
| X17 | Zending gewogen en gewicht bepaald | Shipment weighed and weight determined at IMEC. | 05, Zending gesorteerd |
| X20 | Retourzending ontvangen in distributiecentrum buitenland | Return shipment received in distribution centre abroad | 05, Zending gesorteerd |
| X21 | Retourzending ontvangen in distributiecentrum | Return shipment received in distribution centre | 05, Zending gesorteerd |
| X22 | Zending uit buitenland komt retour | International shipment returned | 05, Zending gesorteerd |
| X50 | Zending in sorteercentrum | Shipment in sorting centre | 05, Zending gesorteerd |
| X51 | Zending is gesorteerd | Shipment has been sorted | 05, Zending gesorteerd |
| X68 | Pakket weer terug in PostNL-proces | Parcel back in PostNL process | 05, Zending gesorteerd |
| Y23 | Adres is gecorrigeerd, nieuwe bezorgpoging volgt | Address corrected, new delivery attempt to follow | 05, Zending gesorteerd |
| Y24 | Adres is gecorrigeerd, nieuwe bezorgpoging volgt | Address corrected, new delivery attempt to follow | 05, Zending gesorteerd |
| Y33 | Aflevering uitgesteld tot volgende werkdag | Delivery postponed until the following working day | 05, Zending gesorteerd |
| Y35 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| Y60 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| Y61 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| Y62 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 05, Zending gesorteerd |
| D08 | We hebben je gemist, we komen nog een keer | We missed you; we’ll try again | 06, Zending niet gesorteerd |
| H10 | Retour, inhoud niet toegestaan | Return, content not permitted | 06, Zending niet gesorteerd |
| K01 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 06, Zending niet gesorteerd |
| K02 | Ontvanger is verhuisd. Zending doorgestuurd naar nieuw adres | Recipient has moved. Shipment forwarded to new address | 06, Zending niet gesorteerd |
| K03 | Zending doorgestuurd naar door geadresseerde gekozen adres. | Shipment forwarded to address chosen by addressee. | 06, Zending niet gesorteerd |
| K30 | Zending kan niet bezorgd worden; Neem contact op met klantenservice | Shipment cannot be delivered | 06, Zending niet gesorteerd |
| K92 | Zending vernietigd | Shipment destroyed | 06, Zending niet gesorteerd |
| V01 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 06, Zending niet gesorteerd |
| V06 | Wegens drukte is je zending vertraagd. Deze zal zo snel mogelijk worden bezorgd | Your shipment has been delayed due to very high traffic. It will be delivered as soon as p | 06, Zending niet gesorteerd |
| Y07 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 06, Zending niet gesorteerd |
| H32 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 07, Zending in distributieproces |
| H35 | Zending is beschadigd, gaat retour afzender | Shipment is damaged, return to sender | 07, Zending in distributieproces |
| J05 | Bezorger is onderweg | Driver is en route | 07, Zending in distributieproces |
| J08 | Bezorgen lukte niet, we proberen het nog een keer | Delivery unsuccessful, we’ll try again | 07, Zending in distributieproces |
| J29 | Zending paste niet door brievenbus, we komen nog een keer | Shipment does not fit through letterbox, we’ll try again | 07, Zending in distributieproces |
| J39 | Aflevering uitgesteld tot volgende werkdag | Delivery postponed until the following working day | 07, Zending in distributieproces |
| J41 | Zending niet toegestaan in de pakketautomaat | Shipment not allowed in the parcel locker | 07, Zending in distributieproces |
| J42 | Zending past niet in de pakketautomaat | Insufficient space in the parcel locker | 07, Zending in distributieproces |
| J45 | Op lijndienst naar distributie depot | On liner service to distribution depot | 07, Zending in distributieproces |
| J47 | Zending niet opgehaald, gaat naar PostNL-punt | Pickup window closed; shipment moved to PostNL pickup point | 07, Zending in distributieproces |
| J48 | Pakket te groot om te bezorgen in de pakketautomaat | Parcel too large for delivery in the parcel locker | 07, Zending in distributieproces |
| J55 | Bezorger is onderweg naar PostNL-punt | Driver is en route to PostNL outlet | 07, Zending in distributieproces |
| J94 | Vrachtzending niet afgeleverd, geadresseerde afwezig | Freight shipment not delivered; addressee absent | 07, Zending in distributieproces |
| J95 | Uitgesteld, gescand op depot | Postponed, scanned at depot | 07, Zending in distributieproces |
| K14 | Wij hebben je gemist, we komen nog een keer | We missed you; we’ll try again | 07, Zending in distributieproces |
| K15 | Fout bij bezorging zending. Nadere informatie volgt | Error during shipment delivery. More information to follow | 07, Zending in distributieproces |
| K70 | Bezorgen lukte niet, zending gaat naar PostNL-punt | Delivery unsuccessful, shipment will go to PostNL outlet | 07, Zending in distributieproces |
| Q15 | Zending is onderweg | Shipment is en route | 07, Zending in distributieproces |
| S05 | Zending is onderweg | Shipment is en route | 07, Zending in distributieproces |
| T02 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 07, Zending in distributieproces |
| X04 | De douane in het land van bestemming heeft je zending goedgekeurd | Customs in the destination country has approved your parcel | 07, Zending in distributieproces |
| X06 | Je zending is onderweg naar de ontvanger | Your shipment is on its way to the recipient | 07, Zending in distributieproces |
| X19 | Zending verzonden naar land van bestemming | Shipment sent to country of destination | 07, Zending in distributieproces |
| X55 | Bezorger is onderweg | Driver is en route | 07, Zending in distributieproces |
| Y05 | Je zending is onderweg naar de ontvanger | Your shipment is on its way to the recipient | 07, Zending in distributieproces |
| H01 | Geweigerd bij bezorging, zending gaat retour afzender | Refused at delivery; return shipment to sender | 08, Zending niet afgeleverd |
| H02 | Adres onjuist, zending gaat retour afzender | Incorrect address; return shipment to sender | 08, Zending niet afgeleverd |
| H03 | Zending niet afgehaald, gaat retour afzender | Shipment not collected, return to sender | 08, Zending niet afgeleverd |
| H04 | Zending is beschadigd, gaat retour afzender | Shipment is damaged, return to sender | 08, Zending niet afgeleverd |
| H05 | We hebben je gemist, zending gaat retour afzender | We missed you; shipment returned to sender | 08, Zending niet afgeleverd |
| H07 | We hebben je gemist, zending gaat retour afzender | We missed you; shipment returned to sender | 08, Zending niet afgeleverd |
| H08 | Aflevercode of legitimatie onjuist, zending retour afzender | Incorrect delivery code or ID, return shipment to sender | 08, Zending niet afgeleverd |
| H09 | Zending niet compleet, retour afzender | Shipment incomplete, return to sender | 08, Zending niet afgeleverd |
| H12 | Zending retour afzender, geadresseerde onjuist | Shipment returned to sender, addressee incorrect | 08, Zending niet afgeleverd |
| H20 | Zending retour afzender | Shipment returned to sender | 08, Zending niet afgeleverd |
| H22 | Zending op verzoek van afzender retour gestuurd | Shipment returned on request of sender | 08, Zending niet afgeleverd |
| H24 | Retour gestuurd door afhaallocatie op verzoek van ontvanger | Returned by pick-up location on recipient’s request | 08, Zending niet afgeleverd |
| H34 | Zending niet afgeleverd | Shipment not delivered | 08, Zending niet afgeleverd |
| H36 | Zending niet bezorgd, adres onjuist | Shipment not delivered; incorrect address | 08, Zending niet afgeleverd |
| H38 | Geweigerd bij bezorging, zending gaat retour afzender | Refused at delivery; return shipment to sender | 08, Zending niet afgeleverd |
| H51 | Zending niet afgeleverd, geen brievenbus. Retour afzender. | Shipment not delivered, no letterbox. Return to sender. | 08, Zending niet afgeleverd |
| H52 | Zending niet afgeleverd, past niet. Retour afzender. | Shipment not delivered, does not fit. Return to sender. | 08, Zending niet afgeleverd |
| J92 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 08, Zending niet afgeleverd |
| K16 | Bezorgadres onbereikbaar, nieuwe poging volgt | Shipment not delivered, address long term unreachable | 08, Zending niet afgeleverd |
| K41 | Rembours zend. niet afgeleverd, ontvanger kan niet betalen | Cash on Delivery shipment not delivered, recipient cannot pay | 08, Zending niet afgeleverd |
| K43 | Zending wordt geretourneerd | Shipment will be returned | 08, Zending niet afgeleverd |
| Y01 | Zending niet bezorgd, adres incorrect | Shipment not delivered; incorrect address | 08, Zending niet afgeleverd |
| Y02 | We hebben je gemist, zending niet bezorgd | We missed you; shipment not delivered | 08, Zending niet afgeleverd |
| Y03 | Zending geweigerd door geadresseerde | Shipment refused by addressee | 08, Zending niet afgeleverd |
| Y04 | Zending beschadigd | Shipment damaged | 08, Zending niet afgeleverd |
| Y08 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 08, Zending niet afgeleverd |
| Y09 | Contact met geadresseerde vanwege incorrect afleveradres | Contact addressee due to incorrect delivery address | 08, Zending niet afgeleverd |
| Y10 | We hebben je gemist, we komen nog een keer | We missed you; we’ll try again | 08, Zending niet afgeleverd |
| Y11 | Zending beschadigd, contact gezocht met ontvanger | Shipment damaged, attempt made to contact recipient | 08, Zending niet afgeleverd |
| Y12 | Adres incorrect, PostNL neemt contact op met afzender | Address incorrect, PostNL will contact sender | 08, Zending niet afgeleverd |
| Y13 | Zending geweigerd, PostNL zoekt contact met afzender | Shipment refused, PostNL contacting sender | 08, Zending niet afgeleverd |
| Y14 | Zending beschadigd | Shipment damaged | 08, Zending niet afgeleverd |
| Y15 | Zending niet bezorgd, contact met afzender | Shipment not delivered, sender contacted | 08, Zending niet afgeleverd |
| Y16 | Adres incorrect, zending retour afzender | Address incorrect, return shipment to sender | 08, Zending niet afgeleverd |
| Y17 | Zending niet bezorgd, adres incorrect | Shipment not delivered; incorrect address | 08, Zending niet afgeleverd |
| Y18 | Zending is beschadigd, zending retour afzender | Shipment is damaged, return shipment to sender | 08, Zending niet afgeleverd |
| Y19 | Zending bevat verboden artikel, zending retour afzender | Shipment contains prohibited item, return shipment to sender | 08, Zending niet afgeleverd |
| Y20 | Zending niet afgehaald, gaat retour afzender | Shipment not collected, return to sender | 08, Zending niet afgeleverd |
| Y21 | Zending retour afzender | Shipment returned to sender | 08, Zending niet afgeleverd |
| Y22 | Zending niet afgeleverd, geadresseerde verhuisd | Shipment not delivered, addressee relocated | 08, Zending niet afgeleverd |
| Y30 | Zending is niet afgeleverd i.v.m. onjuiste postcode | Shipment not delivered due to incorrect postcode | 08, Zending niet afgeleverd |
| Y31 | Zending niet bezorgd, ontbrekende postcode | Shipment not delivered, missing postcode | 08, Zending niet afgeleverd |
| Y32 | Zending niet bezorgd, onbekend adres | Shipment not delivered, address unknown | 08, Zending niet afgeleverd |
| Y36 | Zending niet afgeleverd: identificatie ontvanger ontbreekt | Shipment not delivered: recipient identification missing | 08, Zending niet afgeleverd |
| Y38 | Zending niet afgeleverd: pakket naar depot bestemmingsland | Shipment not delivered: parcel sent to depot in destination country | 08, Zending niet afgeleverd |
| Y39 | Contact met ontvanger om een afspraak te plannen. | Contact recipient to arrange an appointment. | 08, Zending niet afgeleverd |
| Y40 | We hebben je gemist, zending gaat retour afzender | We missed you; shipment returned to sender | 08, Zending niet afgeleverd |
| Y41 | Zending is niet afgeleverd. Toegangscode locatie ontbreekt | Shipment not delivered. Location access code is missing | 08, Zending niet afgeleverd |
| Y42 | Zending is niet afgeleverd, geadresseerde is onbereikbaar | Shipment not delivered, addressee unavailable | 08, Zending niet afgeleverd |
| Y43 | Zending vertraagd wegens gesloten locatie geadresseerde | Shipment delayed as addressee location is closed | 08, Zending niet afgeleverd |
| Y44 | Zending door ontvanger geweigerd wegens beschadiging. | Shipment refused by recipient due to damage. | 08, Zending niet afgeleverd |
| Y50 | Zending geweigerd; onvolledig | Shipment refused, incomplete | 08, Zending niet afgeleverd |
| Y71 | Zending is vermist | Shipment missing | 08, Zending niet afgeleverd |
| J59 | Pakket wordt vandaag toch nog via een koerier bij je bezorgd | Parcel will be delivered to you today by courier | 09, Zending bij douane |
| X30 | Zending vertraagd in land van bestemming door aanvullend onderzoek bij inklaring | Shipment delayed in destination country due to additional investigation at customs clea | 09, Zending bij douane |
| X60 | Invoeraangifte ingediend door PostNL | Import declaration submitted by PostNL | 09, Zending bij douane |
| X61 | Invoeraangifte succesvol afgerond | Import declaration completed successfully | 09, Zending bij douane |
| X62 | Aanvullende aangifte is ingediend | Additional declaration has been submitted | 09, Zending bij douane |
| X63 | Zending vertraagd vanwege steekproefcontrole bij inklaring | Shipment delayed due to sample check at customs clearance | 09, Zending bij douane |
| X64 | Zending vertraagd vanwege steekproefcontrole bij inklaring | Shipment delayed due to sample check at customs clearance | 09, Zending bij douane |
| X65 | Aanvullende aangifte succesvol afgerond bij douane | Additional customs declaration completed successfully | 09, Zending bij douane |
| X66 | Het aangifteproces van de zending is stopgezet | Shipment declaration process has been stopped | 09, Zending bij douane |
| Y25 | De zending ligt bij de douane in het land van bestemming voor verdere afhandeling | The shipment is with the customs authorities in the destination country for further proc | 09, Zending bij douane |
| Y29 | De zending is vernietigd namens de douane in land van bestemming | The shipment has been destroyed on behalf of customs in the destination country | 09, Zending bij douane |
| I01 | Zending is bezorgd | Shipment delivered | 11, Zending afgeleverd |
| I03 | Zending is bezorgd | Shipment delivered | 11, Zending afgeleverd |
| I05 | Zending is bezorgd in de brievenbus | Shipment in letterbox | 11, Zending afgeleverd |
| I06 | Zending gesorteerd, wordt overgedragen aan geadresseerde | Shipment sorted, will be transferred to addressee | 11, Zending afgeleverd |
| I07 | Retourzending gesorteerd, wordt overgedragen aan afzender | Return shipment sorted, will be transferred to sender | 11, Zending afgeleverd |
| I09 | Zending afgeleverd in pakketkluis | Shipment delivered in personal parcel locker | 11, Zending afgeleverd |
| I10 | Zending is bezorgd bij de buren | Shipment delivered to neighbour | 11, Zending afgeleverd |
| I11 | Zending is bezorgd in de brievenbus | Shipment in letterbox | 11, Zending afgeleverd |
| I12 | Zending is bezorgd op de afgesproken plek | Shipment delivered to indicated location | 11, Zending afgeleverd |
| I22 | Zending is afgehaald bij PostNL-punt | Shipment collected at PostNL outlet | 11, Zending afgeleverd |
| I23 | Zending is overhandigd aan ontvanger | Shipment has been handed over to recipient | 11, Zending afgeleverd |
| J23 | Zending kan worden afgehaald bij de pakketautomaat | Shipment can be collected at the parcel locker | 11, Zending afgeleverd |
| J63 | Retourzending afgeleverd | Return shipment delivered | 11, Zending afgeleverd |
| J91 | Gedeeltelijk manco aangeleverde zending afgeleverd | Partially-defective shipment delivered | 11, Zending afgeleverd |
| K91 | In opslag i.v.m. calamiteit tot nader order | In storage because of closed return address – coronavirus measure | 11, Zending afgeleverd |
| X24 | Zending retour gestuurd naar zakelijke postbushouder in het buitenland. | Shipment returned to business PO Box holder abroad | 11, Zending afgeleverd |
| Y26 | Zending af te halen bij postbus | Shipment to be collected at PO Box | 11, Zending afgeleverd |
| Z01 | Yes! Je zending is bezorgd bij de ontvanger | Yes! Your shipment has been delivered to the recipient | 11, Zending afgeleverd |
| Z02 | Yes! Je zending is bezorgd bij de ontvanger | Yes! Your shipment has been delivered to the recipient | 11, Zending afgeleverd |
| Z03 | Yes! Je zending is bezorgd bij de ontvanger | Yes! Your shipment has been delivered to the recipient | 11, Zending afgeleverd |
| Z04 | Yes! Je zending is bezorgd bij de ontvanger | Yes! Your shipment has been delivered to the recipient | 11, Zending afgeleverd |
| Z05 | Je zending is bezorgd bij buren in het land van bestemming | Parcel was delivered to neighbours in destination country | 11, Zending afgeleverd |
| Z06 | Yes! Je zending is opgehaald bij een ophaalpunt | Yes! Your shipment has been picked up at a collection point | 11, Zending afgeleverd |
| Z08 | Yes! Je zending is bezorgd bij de ontvanger | Yes! Your shipment has been delivered to the recipient | 11, Zending afgeleverd |
| Z09 | Je zending is bezorgd op de veilige locatie van je ontvanger | Your parcel has been delivered to recipient's safe location | 11, Zending afgeleverd |
| I08 | Zending beschikbaar op PostNL-punt | Shipment available at PostNL outlet | 12, Zending beschikbaar op afhaallocatie |
| J02 | Pakket ligt voor je klaar op PostNL-punt | Shipment to be collected at PostNL outlet | 12, Zending beschikbaar op afhaallocatie |
| J12 | Pakket ligt voor je klaar op PostNL-punt | Shipment to be collected at PostNL outlet | 12, Zending beschikbaar op afhaallocatie |
| J23 | Zending kan worden afgehaald bij de pakketautomaat | Shipment can be picked up at the parcel machine | 12, Zending beschikbaar op afhaallocatie |
| J52 | Zending af te halen bij postbus-locatie | Shipment to be collected at PO Box location | 12, Zending beschikbaar op afhaallocatie |
| X05 | Zending af te halen bij afhaallocatie | Shipment to be collected at pick-up location | 12, Zending beschikbaar op afhaallocatie |
| A20 | Verzoek tot betaling kosten voor zending verstuurd | Request for payment of shipment costs sent | 13, Voorgemeld: nog niet aangenomen |
| A21 | Je hebt betaald, we maken je pakket klaar voor bezorging | Payment for shipment costs received | 13, Voorgemeld: nog niet aangenomen |
| A22 | Verzoek tot betaling geweigerd | Request for payment refused | 13, Voorgemeld: nog niet aangenomen |
| Q02 | Transactie op PostNL-punt geannuleerd | Transaction cancelled at PostNL outlet | 13, Voorgemeld: nog niet aangenomen |
| X03 | De douane in het land van bestemming checkt je zending | Customs in the destination country is checking your shipment | 13, Voorgemeld: nog niet aangenomen |
| M01 | Pakket niet fysiek aangeboden aan PostNL | Shipment not physically presented to PostNL | 14, Voorgemeld: definitief niet aangenomen |
| G03 | Door grote drukte duurt het wat langer dan normaal. We doen er alles aan om je pakket zo snel mogelijk te | Sorry, delivery time has been updated | 15, Manco collectie |
| G01 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 16, Manco sortering |
| G02 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 16, Manco sortering |
| G05 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 16, Manco sortering |
| H23 | Geannuleerd door PostNL, geen bezorgafspraak kunnen maken. | Cancelled by PostNL, no delivery appointment could be made. | 17, Manco distributie |
| K90 | Nog geen status bekend. Probeer later opnieuw. | Status as yet unknown. Try again later. | 17, Manco distributie |
| F03 | Zending niet verwerkt vanwege ontbrekende verzendgegevens | Shipment not processed because of missing shipment details | 19, Zending afgekeurd |
| F04 | Zending niet verwerkt vanwege ontbrekende verzendgegevens | Shipment not processed because of missing shipment details | 19, Zending afgekeurd |
| F05 | Zending wordt niet verwerkt. Afhaalcontract ontbreekt | Shipment will not be processed. Collection contract missing | 19, Zending afgekeurd |
| F06 | Zending wordt niet verwerkt. Postcode afhaaladres onbekend. | Shipment will not be processed. Collection address post code unknown. | 19, Zending afgekeurd |
| F07 | Zending wordt niet verwerkt. Postcode bezorgadres onbekend. | Shipment will not be processed. Delivery address post code unknown. | 19, Zending afgekeurd |
| F08 | Zending niet verwerkt. Afhaaldatum ligt in het verleden. | Shipment not processed. Collection date is in the past. | 19, Zending afgekeurd |
| F10 | Zending wordt niet verwerkt. Afhaaldatum is geen werkdag. | Shipment will not be processed. Collection date is not a working day. | 19, Zending afgekeurd |
| A76 | Zending aangekomen in Nederland | Shipment arrived in the Netherlands | 20, Zending in inklaringsproces |
| X10 | Er ontbreken pakket gegevens. Je ontvangt van ons een informatieverzoek | Parcel details missing. You will receive an information request from us | 20, Zending in inklaringsproces |
| X67 | Wacht op betaling importkosten | Awaiting payment of import costs | 20, Zending in inklaringsproces |
| V02 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 21, Zending in voorraad |
| V03 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 21, Zending in voorraad |
| V04 | Bezorging is vertraagd, te laat aangeleverd bij PostNL | Delivery delayed due to late delivery to PostNL | 21, Zending in voorraad |
| V11 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 21, Zending in voorraad |
| V12 | Ontvangen door PostNL | Received by PostNL | 21, Zending in voorraad |
| V13 | Ontvangen door PostNL | Received by PostNL | 21, Zending in voorraad |
| V21 | Sorry, bezorgmoment is bijgewerkt | Sorry, delivery time has been updated | 21, Zending in voorraad |
| V22 | Zending is bij PostNL | Shipment is at PostNL | 21, Zending in voorraad |
| V23 | Ontvangen door PostNL | Received by PostNL | 21, Zending in voorraad |
| V31 | Ontvangen door PostNL, vertraagd | Received by PostNL, delayed | 21, Zending in voorraad |
| V50 | Ontvangen door PostNL | Received by PostNL | 21, Zending in voorraad |
| I02 | Zending is afgehaald bij PostNL-punt | Shipment collected at PostNL outlet | 22, Zending afgehaald van Postkantoor |
| C01 | Zending is afgehaald door PostNL | Shipment collected by PostNL | 23, Afhaalopdracht gecollecteerd |
| H16 | Bezorging niet gelukt, pakket gaat terug naar de afzender | Shipment not delivered, address long unavailable. Return | 27, Retour Onbestelbaar |
| H25 | Bezorging niet mogelijk, pakket gaat terug naar afzender | Shipment not delivered, location long term unreachable | 27, Retour Onbestelbaar |
| Y37 | Zending niet afgeleverd: neem contact op met locale bezorger | Shipment not delivered: contact local deliverer | 28, Retour Foutieve aflevercode |
| A72 | Zending is klaar voor transport naar Nederland | Shipment is ready for transport to the Netherlands | 31, Zending klaar voor transport naar land van bestemming |
| A74 | Zending is ontvangen door partner in land van verzending | Shipment received by partner in country of shipment | 31, Zending klaar voor transport naar land van bestemming |
| A75 | Zending is onderweg naar Nederland | Shipment is en route to the Netherlands | 31, Zending klaar voor transport naar land van bestemming |
| X15 | Zending gesorteerd in land van bestemming | Shipment sorted at IMEC in destination country. | 31, Zending klaar voor transport naar land van bestemming |
| A41 | Klantenservice Extra@Home heeft contact gehad | Extra@Home Customer Service has made contact | 99, Niet van toepassing |
| A46 | Verzoek van ontvanger tot retour sturen door afhaallocatie | Recipient request for pick-up location to return shipment | 99, Niet van toepassing |
| A73 | Zending is gecollecteerd door partner | Shipment has been collected by partner | 99, Niet van toepassing |
| A94 | Zelf bezorging gewijzigd | Delivery changed by customer | 99, Niet van toepassing |
| B06 | Zending geaccepteerd door PostNL | Shipment accepted by PostNL IMEC. | 99, Niet van toepassing |
| C02 | Gescand bij PostNL-selfservicepunt | Scanned at PostNL service point | 99, Niet van toepassing |
| H15 | Zending te groot of te zwaar, retour afzender | Shipment too large or too heavy, return to sender | 99, Niet van toepassing |
| H17 | Waarde is hoger dan toegestaan door douane. Retour afzender. | Value exceeds maximum customs value. Return to sender. | 99, Niet van toepassing |
| H18 | Bezorging niet gelukt, pakket gaat terug naar de afzender | Delivery failed, package goes back to sender | 99, Niet van toepassing |
| H30 | Verzender heeft de zendingsopdracht geannuleerd | Sender has cancelled the shipment order | 99, Niet van toepassing |
| J56 | We zijn onderweg om je zending af te halen | We are en route to pickup address | 99, Niet van toepassing |
| J80 | Deze zending heeft nog geen afleverscan gekregen | No delivery scan for this shipment yet | 99, Niet van toepassing |
| K25 | Zending vertraagd, locatie onbereikbaar voor verwerking | Shipment delayed, location unreachable for processing | 99, Niet van toepassing |
| K71 | Bezorgen lukte niet, zending gaat naar PostNL-punt | We missed you, shipment sent to PostNL retail point | 99, Niet van toepassing |
| P20 | Afgesproken plek is niet veilig, diefstalgevoelig | Appointed place is not safe, prone to theft | 99, Niet van toepassing |
| P21 | Zending kan niet in brievenbus | Shipment can't be delivered in letterbox | 08 - zending niet afgeleverd |
| P22 | Afgesproken plek is nat, niet overdekt | Appointed place is wet, not covered | 99, Niet van toepassing |
| P23 | Afgesproken plek is niet toegankelijk/beschikbaar | Appointed place is not accessible/available | 99, Niet van toepassing |
| P24 | Afgesproken plek volstaat niet, afmetingen pakket te groot | Appointed place is not sufficient, package dimensions too large | 99, Niet van toepassing |
| Q14 | Zending uit transport gehaald voor controle | Shipment removed from transport for inspection | 99, Niet van toepassing |
| Q16 | Pakket in depot, gaat onderweg naar land van bestemming | Package in depot, goes enroute to country of destination | 99, Niet van toepassing |
| Q17 | Je pakket is klaar voor verzending naar Europa | Your parcel is ready for shipment to Europe | 99, Niet van toepassing |
| Q18 | Je pakket is klaar voor verzending naar Nederland | Your parcel is ready for shipment to The Netherlands | 99, Niet van toepassing |
| Q19 | Je pakket is onderweg, het is nog niet ontvangen door PostNL | Shipment still in transit | 99, Niet van toepassing |
| X16 | Zending voorgemeld en gesorteerd door PostNL | Shipment pre-alerted by PostNL and sorted at IMEC. | 99, Niet van toepassing |
| X52 | Je zending wacht op bezorging in het land van bestemming | Your parcel is awaiting delivery in the destination country | 99, Niet van toepassing |
| Y45 | Pakket definitief uit proces gehaald i.v.m. verboden inhoud. | Parcel permanently removed from process due to prohibited contents. | 99, Niet van toepassing |
| Y46 | Pakket overschrijdt douanewaarde, transport is uitgesteld | Parcel exceeds customs value, transport is postponed | 99, Niet van toepassing |
| Y47 | Retour afzender: ontbrekend/onjuist exportformulier | Return to sender because of a missing/incorrect export form | 99, Niet van toepassing |
| Y48 | Pakket onbestelbaar: fout exportformulier & geen retouradres | Parcel is undeliverable: incorrect export form and missing return adress | 99, Niet van toepassing |
| Y64 | Vertraging door importcontrole in land van bestemming | Sorry, delay due to import controls in destination country | 99, Niet van toepassing |
| Y65 | Je zending is vertraagd door extreme weersomstandigheden | Sorry, shipment delayed due to extreme weather conditions | 99, Niet van toepassing |
| Y66 | Sorry, je zending is vertraagd door IT-problemen | Sorry, your shipment has been delayed due to IT issues | 99, Niet van toepassing |
