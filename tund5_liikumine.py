# Liikumine punktide vahel

def leia_aeg(sihtkoht, transport):
    # ajakulu autoga
    if sihtkoht == 'töö':
        aeg = 40
    elif sihtkoht == 'trenn':
        aeg = 30
    elif sihtkoht == 'pood':
        aeg = 20
    else:
        return None

    if transport == 'buss':
        aeg = aeg * 1.5
    elif transport == 'ratas':
        aeg = aeg * 2.5
    elif transport != 'auto':
        return None

    return int(aeg)


sihtkoht = input("Sisesta sihtkoht (töö, trenn, pood): ").lower()
transport = input("Sisesta transpordivahend (ratas, buss, auto): ").lower()

aeg = leia_aeg(sihtkoht, transport)

if aeg is None:
    print("Sellist sihtkohta või transpordivahendit ei ole.")
else:
    print("Ada jõuab kohale", aeg, "minutiga.")