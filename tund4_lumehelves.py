# Lumehelves kilpkonnagraafikas
# Kilpkonna käsud loetakse failist lumehelves.txt

from turtle import *

speed(0)
color("blue")
pensize(3)

fail = open("lumehelves.txt", encoding="utf-8")

for rida in fail:
    rida = rida.strip()
    if rida == "":
        continue
    kask = rida.split(',')
    nimi = kask[0].lower()
    vaartus = int(kask[1])

    if nimi == 'otse':
        forward(vaartus)
    elif nimi == 'tagasi':
        backward(vaartus)
    elif nimi == 'parem':
        right(vaartus)
    elif nimi == 'vasak':
        left(vaartus)

fail.close()
hideturtle()
done()