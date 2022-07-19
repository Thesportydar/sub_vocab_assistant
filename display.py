from matplotlib import pyplot as plt
from matplotlib.animation import FuncAnimation
from generator import Generator
from time import sleep

class Display:
    def __init__(self, generator: Generator, escape):
        self._gen = generator
        self._figure, self._ax = plt.subplots()
        self._osd = []
        self._escape = escape

        plt.get_current_fig_manager().resize(1920,1080)
        self._ax.set_xlim(0,25)
        self._ax.set_ylim(0,25)

    def play(self):
        self.clear_display()
        
        for r, t in self._gen.gen_batch():
            self._osd.append(self._ax.add_patch(r))
            self._osd.append(self._ax.add_artist(t))

        self._escape()

    def clear_display(self):
        for x in self._osd:
            x.remove()
        self._osd.clear()

    def get_figure(self):
        return self._figure
