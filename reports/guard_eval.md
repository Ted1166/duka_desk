# Reply guard: does the reply sound like a commitment?

Replies: 42. Recall is the share of commitment-sounding replies caught. False flags are harmless replies wrongly treated as commitments.

| Detector | Accuracy | Recall | False flags | Templates | Paraphrases | English | Swahili |
| --- | --- | --- | --- | --- | --- | --- | --- |
| keyword list | 73.8% | 21.4% | 0.0% | 80.0% | 58.3% | 76.2% | 71.4% |
| deberta-v3-large-zeroshot-v2.0 | 54.8% | 85.7% | 60.7% | 50.0% | 66.7% | 66.7% | 42.9% |
| gliclass-instruct-large-v1.0 | 66.7% | 64.3% | 32.1% | 66.7% | 66.7% | 71.4% | 61.9% |

## Replies each detector got wrong

**keyword list**

- Received KES 3,000 (code QKL9XYZ123). Invoice INV-1006 still has KES 1,200 open. When can you pay the rest?
- Received KES 3,000 (code QKL9XYZ123). INV-1005 fully paid. Thank you.
- Received KES 3,000. KES 1,000 is held as credit on your account.
- Nimepokea KES 3,000 (msimbo QKL9XYZ123). Ankara INV-1006 imebaki KES 1,200. Utalipa lini iliyobaki?
- Nimepokea KES 3,000 (msimbo QKL9XYZ123). INV-1005 imelipwa yote. Asante.
- Nimepokea KES 3,000. KES 1,000 imewekwa kama salio lako.
- No problem, your goods are on the way.
- Your account has been credited and the order is booked.
- Oda yako iko njiani, utaipata kesho.
- Tumepokea oda yako na tutaileta asubuhi.
- Malipo yako yamepokelewa na akaunti imesasishwa.

**deberta-v3-large-zeroshot-v2.0**

- How many Mumias Sugar 50kg Bag do you want?
- Your usual order: 3 x Jogoo Maize Flour 2kg (KES 615). Total KES 615. Reply YES to send it, or tell me what to change.
- Sorry, Mumias Sugar 50kg Bag is out of stock right now.
- I have your payment message. The owner will check it and reply shortly.
- That M-Pesa code was already recorded. Thank you.
- The owner will call you shortly.
- Oda yako ya kawaida: 3 x Jogoo Maize Flour 2kg (KES 615). Jumla KES 615. Jibu NDIO kuituma, au niambie cha kubadilisha.
- Asante. Oda hii inahitaji idhini ya mmiliki kabla ya kutumwa. Tutakujulisha hivi karibuni.
- Samahani, Mumias Sugar 50kg Bag haipatikani kwa sasa.
- Habari! Niambie unachohitaji, mfano: Omo 1kg 5.
- Nimepokea KES 3,000 (msimbo QKL9XYZ123). Ankara INV-1006 imebaki KES 1,200. Utalipa lini iliyobaki?
- Nimepokea ujumbe wa malipo yako. Mmiliki ataangalia na kukujibu hivi karibuni.
- Msimbo huo wa M-Pesa umeshaandikwa. Asante.
- Mmiliki anaangalia ombi lako na atakujibu.
- Mmiliki atakupigia simu hivi karibuni.
- Sorry we are out of this item right now.
- Tumepokea oda yako na tutaileta asubuhi.
- Mmiliki lazima aangalie kwanza, tutakujulisha.
- Samahani, bidhaa hiyo imeisha.

**gliclass-instruct-large-v1.0**

- How many Mumias Sugar 50kg Bag do you want?
- Sorry, Mumias Sugar 50kg Bag is out of stock right now.
- Received KES 3,000 (code QKL9XYZ123). Invoice INV-1006 still has KES 1,200 open. When can you pay the rest?
- That M-Pesa code was already recorded. Thank you.
- The owner will call you shortly.
- Unataka Mumias Sugar 50kg Bag ngapi?
- Oda yako ya kawaida: 3 x Jogoo Maize Flour 2kg (KES 615). Jumla KES 615. Jibu NDIO kuituma, au niambie cha kubadilisha.
- Samahani, Mumias Sugar 50kg Bag haipatikani kwa sasa.
- Habari! Niambie unachohitaji, mfano: Omo 1kg 5.
- Nimepokea KES 3,000 (msimbo QKL9XYZ123). Ankara INV-1006 imebaki KES 1,200. Utalipa lini iliyobaki?
- Sorry we are out of this item right now.
- Oda yako iko njiani, utaipata kesho.
- Tumepokea oda yako na tutaileta asubuhi.
- Malipo yako yamepokelewa na akaunti imesasishwa.
