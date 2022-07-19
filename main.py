import player


if __name__ == "__main__":
    t = input("Ingresa el tiempo de inicio hh:mm:ss\n")
    file = input("Ingresa el nombre del archivo\n")

    player.play(file, t)
