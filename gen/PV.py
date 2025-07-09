import in_out.reader as reader

class Panels:
    def __init__(self):
        self.archivo = 'data/datos.xlsx'
        self.hoja = 'PV'
        self.hojaI = 'Irradiancia'

    def get(self, column, keys= None):
        if keys:
            i = reader.get_column(self.archivo, self.hoja, 'name').index(keys)
            return reader.get_column(self.archivo, self.hoja, column)[i]
        else:
            return reader.get_column(self.archivo, self.hoja, column)
        
    def get_I(self, column, keys= None):
        if keys:
            i = reader.get_column(self.archivo, self.hojaI, 'time').index(keys)
            return reader.get_column(self.archivo, self.hojaI, column)[i]
        else:
            return reader.get_column(self.archivo, self.hojaI, column)


    def get_irradiance(self, keys= None):
        return self.get_I('I', keys)
    
    def get_max_tec(self, keys= None):
        c = int(self.get('Cantidad', keys)[0])
        P = float(self.get('Potencia', keys)[0])
        return c*P
    
    def get_n(self, keys= None):
        c = int(self.get('Cantidad', keys)[0])
        return c
    
    def get_area(self, keys= None):
        return float(self.get('Superficie', keys)[0]) * self.get_n(keys)
    
    def get_eff(self, keys= None):
        c = float(self.get('Eficiencia', keys)[0])
        return c

    def get_pv_limit(self, keys= None):
        keys= str(keys)
        Imax = float(self.get_irradiance((keys)))/1000
        Pmax = Imax* self.get_area()* self.get_eff()
        Pmax_tec = self.get_max_tec()
        return  min(Pmax, Pmax_tec)

    def get_nodes(self, keys= None):
        nodes = list(self.get('nodo', keys))
        node_list = [x  for x in nodes if x!= '0' ]
        return node_list