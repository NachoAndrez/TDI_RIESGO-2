import in_out.reader as reader

class ConvGen:
    def __init__(self):
        self.archivo = 'data/datos.xlsx'
        self.hoja = 'Trucks'

    def get(self, column, keys= None):
        if keys:
            i = reader.get_column(self.archivo, self.hoja, 'name').index(keys)
            return reader.get_column(self.archivo, self.hoja, column)[i]
        else:
            return reader.get_column(self.archivo, self.hoja, column)

    def get_names(self, keys= None):
        return self.get('name', keys)