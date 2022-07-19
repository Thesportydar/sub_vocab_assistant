import re
import numpy as np
from googletrans import Translator


class LineTranslator:
    pattern = r'<i>|</i>|[!"#$%&()*+,-./:;<=>?@[\]^_`{|}~0-9]'
    post_composed = ["out", "in", "up", "down", "on", "off", "into",
                     "back", "is", "are", "am"]
    pre_composed = ["to"]
    to_delete = ["this", "the", "these", "right", "our", "they", "that",
                 "both", "bad", "dramatic", "been", "don't", "how", "know",
                 "and", "than", "it's", "you"]

    def __init__(self, dictionary={}, updates={}, src='en', dest='es',
                 dont_translate=[]):
        self.dictionary = dictionary
        self.updates = updates
        self.src = src
        self.dest = dest
        self.translator = Translator()
        self.dont_translate = dont_translate

    def get_pack(self):
        return [[1, LineTranslator.post_composed,
                 lambda arr, x: " ".join(arr[x-1:x+1])],
                [0, LineTranslator.pre_composed,
                 lambda arr, x: " ".join(arr[x:x+2])],
                [0, LineTranslator.to_delete + self.dont_translate,
                 lambda *_: ""]]

    @staticmethod
    def __clean_str(s):
        result = s.lower()
        result = result.encode('ascii', 'ignore').decode()
        result = re.sub('\n', " ", result)
        result = re.sub(LineTranslator.pattern, '', result)
        result = re.sub(' +', ' ', result)
        return result.strip()

    def clean_words(self, words):
        for j, comp, func in self.get_pack():
            for i in range(j, len(words)):
                if words[i] in comp:
                    words[i] = func(words, i)

        for i in range(len(words)):
            if len(words[i]) < 3:
                words[i] = ""

        return np.unique(np.array(words))[1:]

    def translate(self, x):
        return self.translator.translate(x, src=self.src, dest=self.dest).text

    def translate_line(self, text):
        words = LineTranslator.__clean_str(text).split(" ")
        unique = self.clean_words(words)

        result = []
        for x in unique:
            try:
                aux = self.dictionary.get(x)

                if aux is None:
                    trad = self.translate(x)
                    self.updates[x] = trad
                    self.dictionary[x] = trad
                    result.append([x, trad])
                else:
                    result.append([x, aux])

            except Exception:
                result.append([x, "None"])
                self.dont_translate.append(x)

        return result
