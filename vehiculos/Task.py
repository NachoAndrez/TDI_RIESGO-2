import in_out.reader as reader
import vehiculos.EV as EV

class Task:
    def __init__(self):
        self.archivo_min = 'data/output_opt_min.csv'
        self.archivo_max = 'data/output_opt_max.csv'

    def get_task(self, archivo):
        return reader.read_csv(archivo)
    
    def get_summary_task(self, archivo):
        df = self.get_task(archivo)
    
        # Eliminamos la columna que ordena la secuencia dentro de cada intervalo
        df_temp = df.drop(columns=['extraction_number'])
        conteos = df_temp.value_counts().reset_index(name='n_trips')
        
        # Eliminamos la columna interval para reordenar secuencia final
        df_temp = conteos.drop(columns=['interval'])
        conteos = df_temp.value_counts().reset_index(name='n_tasks')
        conteos = conteos.sort_values(by=['vehicle_name', 'extraction_point']).reset_index(drop=True)
        conteos = conteos.drop(columns=['dump_point'])
        return conteos
    
    def get_task_per_EV(self, archivo, keys):
        summary= self.get_summary_task(archivo)
        return summary[summary['vehicle_name'] == keys].reset_index(drop=True)
    
    def get_task_max_per_EV(self, keys):
        task_max = self.get_task_per_EV(self.archivo_max, keys).drop(columns=['vehicle_name'])
        return task_max
    
    def get_task_min_per_EV(self, keys):
        task_min = self.get_task_per_EV(self.archivo_min, keys).drop(columns=['vehicle_name'])
        return task_min
    
    def get_energy_per_task(self, EV, point):
        summary= self.get_summary_task(self.archivo_min)
        energia = summary[summary['vehicle_name'] == EV].reset_index(drop=True)
        energia = energia[energia['extraction_point'] == point].reset_index(drop=True)
        energy_per_taks = list(energia['energy'])
        return energy_per_taks[0]
    
    def get_n_per_task(self, EV, point):
        summary= self.get_summary_task(self.archivo_min)
        n_trips = summary[summary['vehicle_name'] == EV].reset_index(drop=True)
        n_trips = n_trips[n_trips['extraction_point'] == point].reset_index(drop=True)
        n_trips_per_taks = list(n_trips['n_trips'])
        return n_trips_per_taks[0]
    
    def get_min_tasks(self, EV, point):
        summary= self.get_summary_task(self.archivo_min)
        n_task = summary[summary['vehicle_name'] == EV].reset_index(drop=True)
        n_task = n_task[n_task['extraction_point'] == point].reset_index(drop=True)
        n_per_taks = list(n_task['n_tasks'])
        return n_per_taks[0]
    
    def get_max_tasks(self, EV, point):
        summary= self.get_summary_task(self.archivo_max)
        n_task = summary[summary['vehicle_name'] == EV].reset_index(drop=True)
        n_task = n_task[n_task['extraction_point'] == point].reset_index(drop=True)
        n_per_taks = list(n_task['n_tasks'])
        return n_per_taks[0]
    
    def get_list_min_per_EV(self, keys):
        task_min = self.get_task_per_EV(self.archivo_min, keys).drop(columns=['vehicle_name'])
        return task_min['extraction_point']

    def get_list_max_per_EV(self, keys):
        task_max = self.get_task_per_EV(self.archivo_max, keys).drop(columns=['vehicle_name'])
        return task_max['extraction_point']