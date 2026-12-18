# Tooted ostukorvis (while tsükkel)

ostukorv = []

while True:
    toode = input("Lisa toode ostukorvi (toote nimi) või vaata sisestatuid tooteid ('q'): ")
    if toode == 'q':
        break
    ostukorv.append(toode.capitalize())

ostukorv.sort()

print("Ostukorvis on", len(ostukorv), "toodet:")
while ostukorv:
    print(ostukorv.pop(0))