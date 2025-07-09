import in_out.reader as reader

class BESS:
    def __init__(self):
        self.archivo = 'data/datos.xlsx'
        self.hoja = 'Baterias'

    def get(self, column, keys= None):
        if keys:
            i = reader.get_column(self.archivo, self.hoja, 'name').index(keys)
            return reader.get_column(self.archivo, self.hoja, column)[i]
        else:
            return reader.get_column(self.archivo, self.hoja, column)

    def get_names(self, keys= None):
        return self.get('name', keys)
    
    def get_battery_eta_c(self, keys= None):
        return self.get('ch_eff', keys)
    
    def get_battery_eta_d(self, keys= None):
        return self.get('dis_eff', keys)
    
    def get_node(self, keys= None):
        return self.get('nodo', keys)
    
    def get_Pmax_dis(self, keys= None):
        return self.get('P_DIS', keys)
    
    def get_Pmax_ch(self, keys= None):
        return self.get('P_CH', keys)
    
    def get_SoC_max(self, keys= None):
        return self.get('Capacidad', keys)