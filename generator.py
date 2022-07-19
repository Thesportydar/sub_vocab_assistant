from matplotlib import pyplot as plt
from math import ceil
import re


class Generator:
    COLORS = ['#ff8fc7', '#32aff8', '#fa374c', '#7422d2', '#40ff00', '#ffcf00', '#1696f6', '#b3ff81', '#00cf76', '#f6f2e0', '#ec23ff', '#f60814', '#fb3774']

    def __init__(self, data, batch_size=25, wxh=(5,5), columns=5):
        self._data = data
        self._i = 0
        self._batch_size = batch_size
        self._width = wxh[0]
        self._height = wxh[1]
        self._points = Generator._gen_points(batch_size, columns, *wxh)

    def gen_batch(self):
        result = []
        for i, (point, data) in enumerate(zip(self._points, self._get_data())):
            result.append((plt.Rectangle(point, width=self._width,
                                         height=self._height,
                                         color=Generator.COLORS[i %
                                            len(Generator.COLORS)]),
                           plt.text(point[0]+(self._width/2), point[1]+(self._height/2),
                               data, ha='center', va='center', fontsize=20, weight='bold')))
        self._i += 1
        return result

    @staticmethod
    def _gen_points(batch_size, columns, width, height):
        points =[]
        for j in range(ceil(batch_size / columns)):
            for i in range(columns):
                points.append((i*width, j*height))

        return points

    def _get_data(self):
        result = []
        for x in self._data[self._i].split(", ")[:-1]:
            result.append(re.sub(" -> ", "\n\n", x))

        return result


if __name__ == "__main__":
    text = ["ascertain\n\ncerciorarse", "like\n\nme gusta", "now\n\nahora",
            "that's\n\nese es", "to ascertain\n\npara determinar", "trying\n\ndifícil",
            "we're\n\nfueron", "what\n\nqué", "where\n\ndónde", "where is\n\ndónde está",
            "best\n\nmejor", "for\n\npor", "her\n\nsu", "insane\n\nNone",
            "safety\n\nla seguridad", "this is\n\nesto es", "el's\n\nEL's",
            "get\n\nobtener", "gonna\n\nir a", "long\n\nNone", "long is\n\nlargo es",
            "powers\n\npotestades", "powers back\n\npoderes de regreso", "take\n\ntomar",
            "to get\n\nLlegar", "training\n\ncapacitación"]
    
    gen = Generator(text)
    fig, ax = plt.subplots()
    manager = plt.get_current_fig_manager()
    manager.resize(1920,1080)
    ax.set_xlim(0,25)
    ax.set_ylim(0,25)

    for r, t in gen.gen_batch():
        ax.add_patch(r)
        ax.add_artist(t)

    plt.show()
