import os
import sys
import logging
import math
import arcpy
import arcpy.mp as mp
from argparse import ArgumentParser
from datetime import datetime as dt
from util.environment import Environment
from util.universal_overlap_tool_call_routine_arcpro import UOT_Setup

def run_app() -> None:
    """
    run_app (function):
                    Controls the flow of the tool by gathering the input parameters, setting up the Water Authorization class object the calling applicable methods
    """
    
    # Gathers input parameters and sets up the Water Authorization calls object
    map_type, out_dir, file_num, lic_num, water_info, temp_pd, temp_st, scale, uot, xlsx, logger, python_dir = \
            get_input_parameters()
    try:
        water = WaterAuthorization(map_type=map_type, out_dir=out_dir, file_num=file_num, lic_num=lic_num, 
                                   water_info=water_info, temp_pd=temp_pd, temp_st=temp_st, scale=scale, uot=uot,   xlsx=xlsx, logger=logger, python_dir=python_dir)
        # Galls the map generation method
        water.generate_map()
        del water
    except Exception as e:
        # Handles and writes unexpected exceptions
        logger.error('Unexpected Exception: %s' % str(e))


def get_input_parameters() -> tuple:
    """
    get_input_parameters (function):
                    Uses the argparse library to gather input paramaters from the user interface. It also 
                    performs basic parameter replacement to account for arcgis '#' in place of null values, as well as setting up the logging object

    Raises:
        Exception:  If the parameter gathering fails for any reason it will end the script

    Returns:
        tuple:      List of the arguments as returned from the argparse as well as any replaced by the function
    """

    try:
        # Set up argument parser and add all arguments corresponding to the arcgis script tool interface
        parser = ArgumentParser(description='This script is used to create the applicable maps and files for any '
                                            'water authorization project')
        parser.add_argument('map_type', type=str, help='Choose the map type to run Regular PLAT, EUGW PLAT, '
                            'Changes in and about a Stream, or Short Term Use')
        parser.add_argument('out_dir', type=str, help='Path to the output folder')
        parser.add_argument('file_num', type=str, help='The water file number')
        parser.add_argument('lic_num', type=str, help='The conditional licence number', default='#')
        parser.add_argument('water_info', type=list, help='Enter the water file information')
        parser.add_argument('temp_pd', type=str, help='Temporary PoD points for use if there are none in the BCGW', 
                            default='#')
        parser.add_argument('temp_st', type=str, help='Short term use/cias points', default='#')
        parser.add_argument('scale', type=str, help='Override default scale value of nearest 5,000', default='#')
        parser.add_argument('uot', type=str, help='Run the Universal Overlap Tool', default='false')
        parser.add_argument('xlsx', type=str, help='xlsx to use for input criteria', default='#')
        parser.add_argument('--log_level', default='INFO', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'], 
                            help='Log level for message output')
        parser.add_argument('--log_dir', default=os.path.join(os.path.dirname(sys.argv[0]),'logs'), 
                            help='Path to the log file directory')

        # Parse through the arguements entered in the script tool
        args = parser.parse_args()

        # Get the arcpy ValueTable parameter. Referencing this parameter normally will not return the appropriate type
        water_info = arcpy.GetParameter(4)

        # Replace any arcgis none values with None
        scale = int(args.scale) if args.scale != '#' else None
        lic_num = args.lic_num if args.lic_num != '#' else None
        temp_pd = args.temp_pd if args.temp_pd != '#' else None
        temp_st = args.temp_st if args.temp_st != '#' else None
        xlsx = args.xlsx if args.xlsx != '#' else None

        # Setting up the logger object
        logger = Environment.setup_logger(args)
        logger.info(f'{sys.argv[0]} {sys.argv[1:]}')
        
        python_dir = os.path.dirname(sys.argv[0])

        return args.map_type, args.out_dir, args.file_num, lic_num, water_info, temp_pd, temp_st, scale, args.uot, \
            xlsx, logger, python_dir
    
    except Exception as e:
        logging.error(f'Unexpected exception, program terminating: {e.message}')
        raise Exception('Errors exist')


class WaterAuthorization:
    def __init__(self, map_type:str, out_dir:str, file_num:str, water_info:arcpy.ValueTable, 
                 logger:logging.Logger, python_dir:str, lic_num:str=None, temp_pd:str=None, temp_st:str=None, scale:int=None, uot:bool=False, xlsx:str=None) -> None:
        """
        __init__ (class method):
                    Initializes the the WaterAuthorization class object

        Args:
                    map_type (str): Type of map to run
                    out_dir (str): Directory where the map will be generated
                    file_num (str): Water file number of the map
                    water_info (arcpy.ValueTable): Information to support map generation such as PODs and appurtenancies
                    logger (logging.Logger): Logger object for message output
                    python_dir (str): Directory script is run from
                    lic_num (str, optional): Conditional licence number. Defaults to None.
                    temp_pd (str, optional): Temporary points of diversion. Defaults to None.
                    temp_st (str, optional): Temporary points for changes in and about a stream or short term use.
                                             Defaults to None.
                    scale (int, optional): Override scale for map generation. Defaults to None.
                    uot (bool, optional): Run the Universal Overlap Tool. Defaults to False.
                    xlsx (str, optional): Excel template to use for the uUniversal Overlap Tool. Defaults to None.
        """

        # Assigning parameters to class variables
        self.out_dir = out_dir
        self.override_scale = scale
        self.logger = logger
        self.logger.info('Creating water authorization object')
        self.map_type = map_type if 'PLAT' in map_type else 'CIAS' if 'CIAS' in map_type else 'STU'
        self.file_number = file_num
        self.licence_number = lic_num
        self.temp_pd = temp_pd
        self.temp_st = temp_st
        self.bl_run_uot = True if uot.lower() == 'true' else False
        self.xlsx_criteria = xlsx
        self.python_dir = python_dir
        
        self.bcgw = os.path.join(python_dir, 'util', 'BCGW_Connection.sde') # Reference pre-created BCGW connection file
        self.temb_gdb = 'memory'
        self.status_shape = None

        # Template aprx and layer files
        self.aprx_template = os.path.join(python_dir, 'util', 'PLAT_Template.aprx')
        self.lyr_cariboo_structures = os.path.join(python_dir, 'util', 'Cariboo_Water_Structures.lyrx')
        self.lyr_cariboo_works = os.path.join(python_dir, 'util', 'Cariboo_Water_Works.lyrx')
        self.lyr_water_polygons = os.path.join(python_dir, 'util', 'Water_Polygons.lyrx')

        # BCGW layers
        self.__crown_permits = os.path.join(self.bcgw, 'WHSE_TANTALIS.TA_CROWN_PERMITS_SVW')
        self.__nr_regions = os.path.join(self.bcgw, 'WHSE_ADMIN_BOUNDARIES.ADM_NR_REGIONS_SP')
        self.__land_districts = os.path.join(self.bcgw, 'WHSE_TANTALIS.TA_LAND_DISTRICTS_SVW')
        self.__water_precincts = os.path.join(self.bcgw, 'WHSE_ADMIN_BOUNDARIES.LWADM_WATMGMT_PREC_AREA_SVW')
        self.__watersheds = os.path.join(self.bcgw, 'WHSE_WATER_MANAGEMENT.WLS_WATER_LIC_WATERSHEDS_SP')
        self.__mapsheet = os.path.join(self.bcgw, 'WHSE_BASEMAPPING.BCGS_20K_GRID')
        self.__privateland = os.path.join(self.bcgw, 'WHSE_CADASTRE.PMBC_PARCEL_FABRIC_POLY_SVW')

        # Field names
        self.fld_pod = 'POD_NUMBER'
        self.fld_wtn = 'WELL_TAG_NUMBER'
        self.fld_file_number = 'FILE_NUMBER'
        self.fld_pid_number = 'PID_NUMBER'
        self.fld_pid_text = 'PID'
        self.fld_pid_format = 'PID_FORMATTED'

        arcpy.env.overwriteOutput = True

        # Create a water file object
        self.water_file = WaterFileInfo()
        self.water_file.file_number = self.file_number

        #Loop through the water info object and assign values to applicable attribute lists
        for i in range(0, water_info.rowCount):
            id_type = water_info.getTrueValue(i, 0)
            id_num = water_info.getTrueValue(i, 1).replace(' ','').split(',')
            if id_type == 'POD Number':
                self.water_file.pod_numbers.extend(id_num)
            elif id_type == 'PID Number':
                self.water_file.pid_numbers.extend(id_num)
            elif id_type == 'Mineral Number':
                self.water_file.mineral_numbers.extend(id_num)
            elif id_type == 'Well Tag Number':
                self.water_file.well_tag_numbers.extend(id_num)
            elif id_type == 'Range Number':
                self.water_file.range_numbers.extend(id_num)
            elif id_type == 'Special Use Permit Number':
                self.water_file.su_numbers.extend(id_num)
        
        # Add licence number if entered by user
        if self.licence_number:
            self.water_file.cl_number.append(self.licence_number)

        # Include CIAS/STU points if entered by user
        if self.temp_st:
            if int(arcpy.GetCount_management(self.temp_st).getOutput(0)) > 0:
                self.water_file.stu_cias.append(self.temp_st)

        # Include temporary ponits of diversion if entered by user
        if self.temp_pd:
            if int(arcpy.GetCount_management(self.temp_pd).getOutput(0)) > 0:
                self.water_file.temp_pods.append(self.temp_pd)
                # Loop through points and extract the pod and well tag numbers
                with arcpy.da.SearchCursor(self.temp_pd, [self.fld_pod, self.fld_wtn]) as s_cursor:
                    for row in s_cursor:
                        if row[0] not in self.water_file.pod_numbers:
                            self.water_file.pod_numbers.append(row[0])
                            str_pod = row[0]
                            if row[1]:
                                str_pod += f' WTN({int(row[1])})'
                            if str_pod not in self.water_file.lst_pod:
                                self.water_file.lst_pod.append(str_pod)


        # Create feature layers of all BCGW layers
        self.lyr_regions = arcpy.MakeFeatureLayer_management(in_features=self.__nr_regions, out_layer='lyr_regions')
        self.lyr_districts = arcpy.MakeFeatureLayer_management(in_features=self.__land_districts, 
                                                               out_layer='lyr_districts')
        self.lyr_precincts = arcpy.MakeFeatureLayer_management(in_features=self.__water_precincts, 
                                                               out_layer='lyr_precincts')
        self.lyr_watersheds = arcpy.MakeFeatureLayer_management(in_features=self.__watersheds, 
                                                                out_layer='lyr_watershed')
        self.lyr_mapsheet = arcpy.MakeFeatureLayer_management(in_features=self.__mapsheet, out_layer='lyr_mapsheet')
        self.lyr_permits = arcpy.MakeFeatureLayer_management(in_features=self.__crown_permits, out_layer='lyr_permits')
        self.lyr_privateland = arcpy.MakeFeatureLayer_management(in_features=self.__privateland, 
                                                                 out_layer='lyr_privateland')
        



    def __del__(self) -> None:
        """
        __del__ (class method):
                    Process to run when the class object is deleted.  Deletes all the feature layer variables to clear up any memory locks
        """
        for lyr in [self.lyr_regions, self.lyr_districts, self.lyr_precincts, self.lyr_watersheds, 
                    self.lyr_mapsheet, self.lyr_permits, self.lyr_privateland]:
            arcpy.Delete_management(in_data=lyr)


    def call_universal_overlap(self):
        """
        call_universal_overlap (class method):
                    Calls the universal overlap tool if selected by the user
        """
        if self.bl_run_uot:
            self.logger.info('Running universal overlap tool')
            uot = UOT_Setup(fc=self.status_shape, xlsx=self.xlsx_criteria, bcgw=self.bcgw)
            uot.run_revolt()


    def create_workspace(self, file_number:str):
        """
        create_workspace (class method):
                    Creates the workspace for the created maps and files

        Args:
                    file_number (str): file number of the file
        """

        # Set up and create the applicable file paths if they do not already exist
        if not self.water_file.out_dir:
            self.water_file.out_dir = \
                os.path.join(self.out_dir, self.water_file.region, file_number)
            self.water_file.out_gdb = \
                os.path.join(self.water_file.out_dir, f'Data_{file_number}.gdb')
            self.water_file.status_dir = \
                os.path.join(self.water_file.out_dir, f'{dt.now().year}_status')
            self.water_file.shape_dir = \
                os.path.join(self.water_file.out_dir, f'{dt.now().year}_shape')
            
            self.logger.info(f'Creating workspace for file {file_number}')
            water_info = self.water_file

            # Create the directories and geodatabase
            if not os.path.exists(water_info.out_dir):
                os.makedirs(water_info.out_dir)
            if not os.path.exists(water_info.shape_dir):
                os.makedirs(water_info.shape_dir)
            if not os.path.exists(water_info.status_dir):
                os.makedirs(water_info.status_dir)
            try:
                arcpy.CreateFileGDB_management(out_folder_path=os.path.dirname(water_info.out_gdb), 
                                           out_name=os.path.basename(water_info.out_gdb))
            except:
                pass

    def generate_map(self):
        """
        generate_map (class method): 
                    Main function used to generate the map reuested
        """

        # Reference aprx template
        self.logger.info(f'Working on {self.map_type} for file: {self.file_number}')
        aprx = mp.ArcGISProject(aprx_path=self.aprx_template)
        
        # Find the applicable layout
        self.logger.info('Opening ArcPro template')
        if self.map_type == 'Regular PLAT':
            map_lyt = aprx.listLayouts(wildcard='REGULAR*')[0]
        elif self.map_type == 'EUGW PLAT':
            map_lyt = aprx.listLayouts(wildcard='EUGW*')[0]
        else:
            map_lyt = aprx.listLayouts(wildcard='CIAS*')[0]
        
        # Remove any layouts that are not needed
        self.logger.info('Removing unnecessary layouts')
        for lyt in aprx.listLayouts():
            if lyt.name != map_lyt.name:
                aprx.deleteItem(lyt)
        map_mp = aprx.listMaps(wildcard='Map*')[0]
        map_mf = map_lyt.listElements('MAPFRAME_ELEMENT', 'MAIN MAPFRAME')[0]


        self.logger.info('Creating map layout')
        map_lyt.name = f'{self.map_type}_{self.file_number}'
        map_mp.name = f'{self.map_type}_{self.file_number}'
        lyr_no_dis = map_mp.listLayers('No Display')[0]
        lst_pod_lyrs = []
        lst_app_lyrs = []
        bl_pod = False
        water_info = self.water_file

        # Loop through the water file information and modify layers in the map as needed
        for src in [water_info.pod_numbers, water_info.pid_numbers, water_info.mineral_numbers, 
                    water_info.well_tag_numbers, water_info.range_numbers, water_info.su_numbers, 
                    water_info.stu_cias, water_info.temp_pods]:
            if not src:
                continue

            # Points of Diversion
            if src == water_info.pod_numbers:
                self.logger.info(f'Searching for pods: {",".join(water_info.pod_numbers)}')
                for pod_name in ['PWD - Application', 'PWD - Licenced']:
                    pod_lyr = map_mp.listLayers(pod_name)[0]
                    str_ids = ','.join(f'\'{id}\'' for id in water_info.pod_numbers)
                    self.water_file.str_pod = str_ids.replace('\'', '')
                    sql = f'{self.fld_pod} IN ({str_ids}) AND {self.fld_file_number} = \'{self.file_number}\''
                    if pod_name == 'PWD - Licenced' and self.licence_number:
                        sql += f' AND LICENCE_NUMBER = {self.licence_number}'
                    pod_lyr.definitionQuery = sql
                    result = int(arcpy.GetCount_management(in_rows=pod_lyr).getOutput(0))
                    # If points of diversion were found
                    if result > 0:
                        self.water_file.int_pods_bcgw = result
                        bl_pod = True
                        pod_lyr.visible = True
                        lst_pod_lyrs.append(pod_lyr)
                        if pod_name == 'PWD - Licenced':
                            with arcpy.da.SearchCursor(pod_lyr, 'LICENCE_NUMBER') as s_cursor:
                                for row in s_cursor:
                                    if row[0] not in self.water_file.cl_number:
                                        self.water_file.cl_number.append(row[0])
                        if not self.water_file.region:
                            self.get_admin_intersects(in_lyr=pod_lyr, file_number=self.file_number)
                        self.get_extent(lyr=pod_lyr, mf=map_mf, bl_works=True)
                        with arcpy.da.SearchCursor(pod_lyr, [self.fld_pod, self.fld_wtn]) as s_cursor:
                            for row in s_cursor:
                                str_pod = row[0]
                                if row[1]:
                                    str_pod += f' WTN({int(row[1])})'
                                if str_pod not in self.water_file.lst_pod:
                                    self.water_file.lst_pod.append(str_pod)
                        if self.map_type == 'EUGW PLAT':
                            for lbl_class in pod_lyr.listLabelClasses():
                                if lbl_class.name == 'PD and WTN':
                                    lbl_class.visible = True
                                else:
                                    lbl_class.visible = False
                    else:
                        pod_lyr.visible = False
                    
                    if self.water_file.region == 'Cariboo' and self.map_type != 'EUGW PLAT':
                        sym = pod_lyr.symbology
                        sym.updateRenderer('SimpleRenderer')
                        sym.renderer.symbol.color = {'RGB' : [0, 0, 0, 100]}
                        sym.renderer.symbol.outlineColor = {'RGB' : [0, 0, 0, 100]}
                        sym.renderer.symbol.size = 11
                        pod_lyr.symbology = sym
                if not bl_pod:
                    self.logger.warning(f'The pod(s) {",".join(water_info.pod_numbers)} do not exist')
            elif src == water_info.pid_numbers:
                self.logger.info(f'Searching for pids: {",".join(water_info.pid_numbers)}')
                lst_pids_int = []
                lst_pids_str = []
                lst_pids_fmt = []
                for id in water_info.pid_numbers:
                    if id.isnumeric():
                        lst_pids_int.append(int(id))
                        lst_pids_str.append(id)
                    else:
                        lst_pids_fmt.append(id)
                pids_int = None
                pids_str = None
                pids_fmt = None
                if lst_pids_int and lst_pids_str:
                    pids_int = ','.join(f'{id}' for id in lst_pids_int)
                    pids_int = f'{self.fld_pid_number} IN ({pids_int})'
                    pids_str = ','.join(f'\'{id}\'' for id in lst_pids_str)
                    pids_str = f'{self.fld_pid_text} IN ({pids_str})'
                
                if lst_pids_fmt:
                    pids_fmt = ','.join(f'\'{id}\'' for id in lst_pids_fmt)
                    pids_fmt = f'{self.fld_pid_format} IN ({pids_fmt})'
                sql = ''
                for lst in [pids_int, pids_str, pids_fmt]:
                    if lst:
                        sql += lst + ' OR '
                if sql:
                    sql = sql[:-4]
                pid_lyr = map_mp.listLayers('PMBC Parcel Cadastre - Fully Attributed - Outlined')[0]
                pid_lyr.definitionQuery = sql
                result = int(arcpy.GetCount_management(in_rows=pid_lyr).getOutput(0))
                if result > 0:
                    pid_lyr = self.appurtenance(lyr=pid_lyr, map_mf=map_mf, lyt=map_lyt)
                    lst_app_lyrs.append(pid_lyr)
                    map_mp.moveLayer(reference_layer=lyr_no_dis, move_layer=pid_lyr, insert_position='BEFORE')
            elif src == water_info.mineral_numbers:
                self.logger.info(f'Searching for mineral numbers: {",".join(water_info.mineral_numbers)}')
                for min_name in ['Mineral and Placer Tenures', 'Major Mines - Permitted Mine Areas', 
                                 'Regional Mines - Permitted Mine Areas']:
                    min_lyr = map_mp.listLayers(min_name)[0]
                    str_ids = ','.join(f'\'{id}\'' for id in water_info.mineral_numbers)
                    if min_name == 'Mineral and Placer Tenures':
                        fld_min = 'TENURE_NUMBER_ID'
                    elif min_name == 'Major Mines - Permitted Mine Areas':
                        fld_min = 'MINE_NUMBER'
                    else:
                        fld_min = 'TENURE_NUMBER'
                    sql = f'{fld_min} IN ({str_ids})'
                    min_lyr.definitionQuery = sql
                    result = int(arcpy.GetCount_management(in_rows=min_lyr).getOutput(0))
                    if result > 0:
                        min_lyr = self.appurtenance(lyr=min_lyr, map_mf=map_mf, lyt=map_lyt)
                        lst_app_lyrs.append(min_lyr)
                        map_mp.moveLayer(reference_layer=lyr_no_dis, move_layer=min_lyr, insert_position='BEFORE')
                    else:
                        min_lyr.visible = False
            elif src == water_info.well_tag_numbers:
                self.logger.info(f'Searching for well numbers: {",".join(water_info.well_tag_numbers)}')
                wtn_lyr = map_mp.listLayers('Water Wells')[0]
                str_ids = ','.join(f'\'{id}\'' for id in water_info.well_tag_numbers)
                self.water_file.str_pod = str_ids.replace('\'', '')
                
                sql = f'{self.fld_wtn} IN ({str_ids})'
                wtn_lyr.definitionQuery = sql
                result = int(arcpy.GetCount_management(in_rows=wtn_lyr).getOutput(0))
                if result > 0:
                    wtn_lyr.visible = True
                    if not self.water_file.region:
                        self.get_admin_intersects(in_lyr=wtn_lyr, file_number=self.file_number)
                    self.get_extent(lyr=wtn_lyr, mf=map_mf, bl_works=True)
                else:
                    wtn_lyr.visible = False
            elif src == water_info.range_numbers:
                self.logger.info(f'Searching for range numbers: {",".join(water_info.range_numbers)}')
                range_lyr = map_mp.listLayers('Range Tenures')[0]
                str_ids = ','.join(f'\'{id}\'' for id in water_info.range_numbers)
                fld_range = 'FOREST_FILE_ID'
                sql = f'{fld_range} IN ({str_ids})'
                range_lyr.definitionQuery = sql
                result = int(arcpy.GetCount_management(in_rows=range_lyr).getOutput(0))
                if result > 0:
                    range_lyr = self.appurtenance(lyr=range_lyr, map_mf=map_mf, lyt=map_lyt)
                    lst_app_lyrs.append(range_lyr)
                    map_mp.moveLayer(reference_layer=lyr_no_dis, move_layer=range_lyr, insert_position='BEFORE')
                else:
                    range_lyr.visible = False
            elif src == water_info.su_numbers:
                self.logger.info(f'Searching for special use numbers: {",".join(water_info.su_numbers)}')
                su_lyr = map_mp.listLayers('Special Use Permits')[0]
                str_ids = ','.join(f'\'{id}\'' for id in water_info.su_numbers)
                fld_su = 'FOREST_FILE_ID'
                sql = f'{fld_su} IN ({str_ids})'
                su_lyr.definitionQuery = sql
                result = int(arcpy.GetCount_management(in_rows=su_lyr).getOutput(0))
                if result > 0:
                    su_lyr = self.appurtenance(lyr=su_lyr, map_mf=map_mf, lyt=map_lyt)
                    lst_app_lyrs.append(su_lyr)
                    map_mp.moveLayer(reference_layer=lyr_no_dis, move_layer=su_lyr, insert_position='BEFORE')
                else:
                    su_lyr.visible = False
            elif src == water_info.stu_cias:
                self.logger.info('Working on short term use/cias points')
                if len(water_info.stu_cias) > 1:
                    merge_points = os.path.join('memory', 'merge_points')
                    arcpy.Merge_management(inputs=water_info.stu_cias, 
                                           output=merge_points)
                    st_lyr = merge_points
                else:
                    st_lyr = water_info.stu_cias[0]
                proj_lyr = os.path.join('memory', 'proj_points')
                arcpy.Project_management(in_dataset=st_lyr, out_dataset=proj_lyr, 
                                         out_coor_system=arcpy.SpatialReference(3005))
                
                st_lyr = arcpy.MakeFeatureLayer_management(in_features=proj_lyr, out_layer='st_lyr')
                if not self.water_file.region:
                    self.get_admin_intersects(in_lyr=st_lyr, file_number=self.file_number)
                if not self.water_file.out_dir:
                    self.create_workspace(file_number=self.file_number)
                out_st = os.path.join(self.water_file.out_gdb, 'stu_cias')
                if self.licence_number:
                    out_st += f'_{self.licence_number}'
                arcpy.CopyFeatures_management(in_features=st_lyr, out_feature_class=out_st)
                lyr = map_mp.addDataFromPath(data_path=out_st)
                self.get_extent(lyr=lyr, mf=map_mf, bl_works=True)
                if self.map_type == 'CIAS':
                    lyr.name = 'Changes in and About a Stream'
                else:
                    lyr.name = 'Short Term Use of Water'
                sym = lyr.symbology
                sym.updateRenderer('SimpleRenderer')
                sym.renderer.symbol.applySymbolFromGallery('Star 3')
                sym.renderer.symbol.color = {'RGB' : [230, 0, 0, 100]}
                sym.renderer.symbol.size = 20
                lyr.symbology = sym

                l_cim = lyr.getDefinition('V3')
                l_cim.labelClasses[0].maplexLabelPlacementProperties.featureWeight = 10
                lyr.setDefinition(l_cim)


                lst_pod_lyrs.append(lyr)
                map_mp.moveLayer(reference_layer=lyr_no_dis, move_layer=lyr, insert_position='BEFORE')


            elif src == water_info.temp_pods:
                self.logger.info('Working on temporary points of diversion')
                proj_lyr = os.path.join('memory', 'proj_points')
                temp_pd_lyr = water_info.temp_pods[0]
                arcpy.Project_management(in_dataset=temp_pd_lyr, out_dataset=proj_lyr, 
                                         out_coor_system=arcpy.SpatialReference(3005))
                temp_pd_lyr = arcpy.MakeFeatureLayer_management(in_features=proj_lyr, out_layer='temp_pd_lyr')
                if not self.water_file.region:
                    self.get_admin_intersects(in_lyr=temp_pd_lyr, file_number=self.file_number)
                if not self.water_file.out_dir:
                    self.create_workspace(file_number=self.file_number)
                out_pd = os.path.join(self.water_file.out_gdb, 'temp_pds')
                if self.licence_number:
                    out_pd += f'_{self.licence_number}'
                
                with arcpy.da.SearchCursor(temp_pd_lyr, [self.fld_pod, self.fld_wtn]) as s_cursor:
                    for row in s_cursor:
                        str_pod = row[0]
                        if row[1]:
                            str_pod += f' WTN({int(row[1])})'
                        if str_pod not in self.water_file.lst_pod:
                            self.water_file.lst_pod.append(str_pod)

                arcpy.CopyFeatures_management(in_features=temp_pd_lyr, out_feature_class=out_pd)
                lyr = map_mp.addDataFromPath(data_path=out_pd)
                self.get_extent(lyr=lyr, mf=map_mf, bl_works=True)
                lyr.name = 'Temporary Point of Diversion'
                pod_lyr = map_mp.listLayers('PWD - Licenced')[0]
                lyr.symbology = pod_lyr.symbology
                temp_lyr = map_mp.listLayers('Temporary Point of Diversion')[0]
                arcpy.ApplySymbologyFromLayer_management(temp_lyr, pod_lyr)
                if self.map_type == 'EUGW PLAT':
                    for lbl_class in lyr.listLabelClasses():
                        if lbl_class.name == 'PD and WTN':
                            lbl_class.visible = True
                        else:
                            lbl_class.visible = False
                
                map_mp.moveLayer(reference_layer=pod_lyr, move_layer=lyr, insert_position='BEFORE')

        if self.map_type == 'EUGW PLAT':           
            for lyr in map_mp.listLayers('Parcels'):
                lyr.showLabels = False
                sym = lyr.symbology
                sym.updateRenderer('SimpleRenderer')
                sym.renderer.symbol.outlineColor = {'RGB' : [100, 100, 100, 100]}
                sym.renderer.symbol.size = 0.1
                lyr.symbology = sym
            for lyr in map_mp.listLayers('FWA - Stream Directions - Points'):
                lyr.visible = False
            for lyr in map_mp.listLayers('Digital Road Atlas - Lines'):
                str_query = 'ROAD_CLASS IN (\'arterial\', \'collector\', \'freeway\', \'highway\', \'lane\',\'local\', \'ramp\')'
                lyr.definitionQuery = str_query
            for lyr in map_mp.listLayers('(1:20,000) Transportation - Roads, Railroads, etc.'):
                lyr.visible = False
            for lyr in map_mp.listLayers('(1:20,000) Water - Rivers, Creeks, Shorelines, etc.'):
                lyr.visible = False
            for lyr in map_mp.listLayers('Basemap - FWA - Stream Network - Streams'):
                lyr.visible = True

        if not self.water_file.out_dir:
            self.create_workspace(file_number=self.file_number)

        for qw_lyr in map_mp.listLayers('AOI - Water Licensed Works*'):
            qw_lyr.definitionQuery = f'WORKS_ID = \'{self.file_number}\''
            if self.map_type != 'EUGW PLAT':
                if self.water_file.region == 'Cariboo':
                    if 'Linear' in qw_lyr.name:
                        lyr_file = arcpy.mp.LayerFile(self.lyr_cariboo_works)
                        lyrx_lyr = lyr_file.listLayers()[0]
                        qw_lyr.symbology = lyrx_lyr.symbology
                    else:
                        lyr_file = arcpy.mp.LayerFile(self.lyr_cariboo_structures)
                        lyrx_lyr = lyr_file.listLayers()[0]
                        qw_lyr.symbology = lyrx_lyr.symbology
            
            if int(arcpy.GetCount_management(qw_lyr).getOutput(0)) > 0:
                self.get_extent(lyr=qw_lyr, mf=map_mf, bl_works=True)
                if 'Linear' in qw_lyr.name:
                    pcl = self.get_permits(lyr_lines=qw_lyr)
                    if pcl:
                        lyr = map_mp.addDataFromPath(data_path=pcl)
                        lyr.name = 'Permit over Crown Land'
                        lyr_file = arcpy.mp.LayerFile(self.lyr_cariboo_works)
                        lyrx_lyr = lyr_file.listLayers()[0]
                        lyr.symbology = lyrx_lyr.symbology
                        map_mp.moveLayer(reference_layer=qw_lyr, move_layer=lyr, insert_position='AFTER')

        if self.map_type == 'Regular PLAT':
            self.logger.info('Creating water polygons layer')
            water_poly_fc = os.path.join(self.water_file.out_gdb, 'water_polygons')
            if not os.path.exists(water_poly_fc):
                arcpy.CreateFeatureclass_management(out_path=os.path.dirname(water_poly_fc),
                                                    out_name=os.path.basename(water_poly_fc),geometry_type='POLYGON', 
                                                    spatial_reference=arcpy.SpatialReference(3005))
                arcpy.AddField_management(in_table=water_poly_fc, field_name='File_Number', field_type='TEXT',
                                          field_length=25)
                arcpy.AddField_management(in_table=water_poly_fc, field_name='Description', field_type='TEXT', 
                                          field_length=50)
            lyr_file = arcpy.mp.LayerFile(self.lyr_water_polygons)
            lyrx_lyr = lyr_file.listLayers()[0]
            lyr = map_mp.addDataFromPath(data_path=water_poly_fc)
            lyr.name = 'Water Polygons'
            lyr.symbology = lyrx_lyr.symbology

        leg = map_lyt.listElements('LEGEND_ELEMENT')[0]
        for app in lst_app_lyrs:
            itm = leg.addItem(app, 'TOP')
            break

        lyt_cim = map_lyt.getDefinition('V3')
        for elm in lyt_cim.elements:
            if elm.name == 'Legend':
                for itm in elm.items:
                    itm.showHeading = False
                    itm.showVisibleFeatures = True
                    if itm.name == 'Appurtenance':
                        itm.showLayerName = False
                        itm.showDescription = False
                        if self.map_type != 'EUGW PLAT':
                            itm.labelSymbol.symbol.height = 6



        map_lyt.setDefinition(lyt_cim)

        pod_itm = [itm for itm in leg.items if itm.name.startswith('PWD')][0]
        temp_itm = None

        for itm in leg.items:
            if itm.name in ['Water Polygons', 'Permit over Crown Land']:
                itm.showVisibleFeatures = True
            if itm.name in ['Temporary Point of Diversion', 'Changes in and About a Stream', 'Short Term Use of Water']:
                temp_itm = itm
                if self.water_file.int_pods_bcgw > 0 or not self.temp_pd:
                    itm.visible = False

        if temp_itm:
            leg.moveItem(reference_item=pod_itm, move_item=temp_itm)

        int_scale_mult = 5000
        mf = map_lyt.listElements('MAPFRAME_ELEMENT', 'MAIN MAPFRAME')[0]
        mf.camera.setExtent(self.water_file.full_extent)
        if mf.camera.scale <= int_scale_mult:
            int_scale_mult = 1000
        app_scale = math.ceil(mf.camera.scale / int_scale_mult) * int_scale_mult
        
        
        if self.override_scale and self.override_scale < app_scale:
            self.water_file.works_extent.XMin -= 300
            self.water_file.works_extent.XMax -= 300
            self.water_file.works_extent.YMin += 300
            self.water_file.works_extent.YMax += 300
            mf.camera.setExtent(self.water_file.works_extent)
            key_mf = map_lyt.listElements('MAPFRAME_ELEMENT', 'KEYMAP')[0]
            key_mf.camera.setExtent(self.water_file.full_extent)
            key_mf.camera.scale = math.ceil(key_mf.camera.scale / 5000) * 5000
            key_mf.visible = True
            elm = map_lyt.listElements('TEXT_ELEMENT', 'KEYMAP SCALE')[0]
            elm.visible = True

        mf.camera.scale = app_scale if not self.override_scale else self.override_scale
        str_pds = '\n'.join(self.water_file.lst_pod)

        for elm in map_lyt.listElements('TEXT_ELEMENT'):
            if elm.name == 'FILE_NUMBER':
                elm.text = self.file_number
            elif elm.name == 'LICENCE_NUMBER':
                elm.text = ','.join(self.water_file.cl_number)
            elif elm.name == 'PW_AND_WTN':
                elm.text = str_pds
            elif elm.name == 'WATER_DISTRICT_PRECINCT':
                elm.text = f'{self.water_file.water_district} / {self.water_file.water_precinct}'
            elif elm.name == 'WATER_DISTRICT':
                elm.text = self.water_file.water_district
            elif elm.name == 'WATER_PRECINCT':
                elm.text = self.water_file.water_precinct
            elif elm.name == 'LAND_DISTRICT':
                elm.text = self.water_file.land_district
            elif elm.name == 'WATERSHED':
                elm.text = self.water_file.watershed
            elif elm.name == 'MAPSHEET':
                elm.text = self.water_file.mapsheet
            elif elm.name == 'PW_LABEL':
                if self.map_type == 'Regular PLAT':
                    if 'PD' in str_pds:
                        elm.text = 'PD  -'
                    elif 'PW' in str_pds:
                        elm.text = 'PW  -'
                    elif 'PG' in str_pds:
                        elm.text = 'PG  -'
            elif elm.name == 'Map Title':
                if self.map_type == 'CIAS':
                    elm.text = 'CHANGE APPROVAL AND NOTIFICATION\n'\
                                '(CHANGES IN AND ABOUT A STREAM)'
                else:
                    elm.text = 'USE APPROVAL: SHORT TERM USE OF WATER'
        for elm in map_lyt.listElements('LEGEND_ELEMENT')[0].items:
            elm.arrangement = 'DescriptionLabelPatch'
        self.logger.info('Saving project file')

        if 'PLAT' in self.map_type:
            if self.licence_number:
                file_lic = f'{self.file_number}_{self.licence_number}'
            else:
                file_lic = f'{self.file_number}'
            aprx_path = os.path.join(self.water_file.out_dir, 
                                 f'FCBC_PLAT_{file_lic}_{dt.now().strftime("%B%Y")}.aprx')
        elif self.map_type == 'CIAS':
            aprx_path = os.path.join(self.water_file.out_dir, 
                                 f'FCBC_CIAS_{self.file_number}_{dt.now().strftime("%B%Y")}.aprx')
        else:
            aprx_path = os.path.join(self.water_file.out_dir, 
                                 f'FCBC_STU_{self.file_number}_{dt.now().strftime("%B%Y")}.aprx')
        aprx.defaultGeodatabase = self.water_file.out_gdb
        aprx.homeFolder = self.water_file.out_dir
        aprx.closeViews('LAYOUTS')
        aprx.listLayouts(f'{self.map_type}_{self.file_number}')[0].openView()
        aprx.saveACopy(file_name=aprx_path)
        
        self.logger.info(f'Exporting file {self.file_number} to pdf')
        map_lyt.exportToPDF(out_pdf=aprx_path.replace('.aprx', '.pdf'), image_compression='JPEG', 
                             layers_attributes='LAYERS_ONLY', image_quality='BETTER')
        
        if lst_pod_lyrs:
            self.export_spatial(lst_pods=lst_pod_lyrs)
        del aprx

        
        self.call_universal_overlap()

        self.logger.info('Opening up created arcpro document')
        os.startfile(os.path.dirname(aprx_path))
        os.startfile(aprx_path)


    def appurtenance(self, lyr, map_mf, lyt):
        lyr.visible = True
        if not self.water_file.region:
            self.get_admin_intersects(in_lyr=lyr, file_number=self.file_number)
        self.get_extent(lyr=lyr, mf=map_mf)

        lyr.name = 'Appurtenance'
        sym = lyr.symbology
        sym.updateRenderer('SimpleRenderer')
        sym.renderer.symbol.outlineColor = {'RGB' : [0, 0, 0, 100]}
        sym.renderer.symbol.size = 2
        if self.map_type != 'EUGW PLAT':           
            sym.renderer.label = 'The boundaries of the land to which this licence is appurtenant are shown as thus:'
        else:
            sym.renderer.label = 'Appurtenance'
        lyr.symbology = sym
        # leg = lyt.listElements('LEGEND_ELEMENT')[0]
        # for itm in leg.items:
        #     if itm.name == 'Appurtenance':
        #         leg.removeItem(itm)


        return lyr
                    
    def get_permits(self, lyr_lines) -> str:
        self.logger.info('Checking for intersecting crown permits')
        arcpy.SelectLayerByLocation_management(in_layer=self.lyr_permits, overlap_type='INTERSECT', 
                                               select_features=lyr_lines)
        result = int(arcpy.GetCount_management(self.lyr_permits).getOutput(0))
        line_clip = os.path.join(self.water_file.out_gdb, 'pcl')
        if self.licence_number:
            line_clip += f'_{self.licence_number}'
        if result > 0:
            line_buffer = os.path.join('memory', 'line_works_buffer')
            arcpy.PairwiseBuffer_analysis(in_features=lyr_lines, out_feature_class=line_buffer, 
                                          buffer_distance_or_field='5 METERS')
            arcpy.PairwiseClip_analysis(in_features=self.lyr_permits, clip_features=line_buffer, 
                                        out_feature_class=line_clip)
            return line_clip
        else:
            self.logger.info('Checking for intersecting crown land')
            arcpy.SelectLayerByLocation_management(in_layer=self.lyr_privateland, overlap_type='INTERSECT', 
                                               select_features=lyr_lines)
            result = int(arcpy.GetCount_management(self.lyr_privateland).getOutput(0))
            if result > 0:
                arcpy.PairwiseErase_analysis(in_features=lyr_lines, erase_features=self.lyr_privateland, out_feature_class=line_clip)
                arcpy.AlterField_management(in_table=line_clip, field='FEATURE_CODE', field_length=25)
                with arcpy.da.UpdateCursor(line_clip, 'FEATURE_CODE') as u_cursor:
                    for row in u_cursor:
                        if row[0] == 'GA08800000':
                            row[0] = 'PCL Ditch'
                        elif row[0] == 'EA21400610':
                            row[0] = 'PCL Pipeline'
                        elif row[0] == 'EA06100200':
                            row[0] = 'PCL Conduit'
                        u_cursor.updateRow(row)
                return line_clip

        return None


    def get_extent(self, lyr, mf, bl_works=False) -> None:
        if arcpy.Describe(value=lyr).shapeType == 'Point':
            geom = None
            with arcpy.da.SearchCursor(lyr, 'SHAPE@') as s_cursor:
                for row in s_cursor:
                    if not geom:
                        geom = row[0].buffer(5)
                    else:
                        geom = geom.union(row[0].buffer(5))
                l_ext = geom.extent
                del geom
        else:
            l_ext = mf.getLayerExtent(lyr)
        if not self.water_file.full_extent:
            self.water_file.full_extent = l_ext
        else:
            f_ext = self.water_file.full_extent
            if l_ext.XMin < f_ext.XMin:
                f_ext.XMin = l_ext.XMin
            if l_ext.YMin < f_ext.YMin:
                f_ext.YMin = l_ext.YMin
            if l_ext.XMax > f_ext.XMax:
                f_ext.XMax = l_ext.XMax
            if l_ext.YMax > f_ext.YMax:
                f_ext.YMax = l_ext.YMax
            self.water_file.full_extent = f_ext
        if bl_works:
            l_ext = mf.getLayerExtent(lyr)
            if not self.water_file.works_extent:
                self.water_file.works_extent = l_ext
            else:
                w_ext = self.water_file.works_extent
                if l_ext.XMin < w_ext.XMin:
                    w_ext.XMin = l_ext.XMin
                if l_ext.YMin < w_ext.YMin:
                    w_ext.YMin = l_ext.YMin
                if l_ext.XMax > w_ext.XMax:
                    w_ext.XMax = l_ext.XMax
                if l_ext.YMax > w_ext.YMax:
                    w_ext.YMax = l_ext.YMax
                
                self.water_file.works_extent = w_ext
        

    def export_spatial(self, lst_pods:list) -> None:
        self.logger.info('Exporting pods to shapefile')
        if not self.licence_number:
            out_shp = os.path.join(self.water_file.shape_dir, f'{self.file_number}.shp')
            out_buffer = os.path.join(self.water_file.status_dir, f'{self.file_number}_50m.shp')
        else:
            out_shp = os.path.join(self.water_file.shape_dir, f'{self.file_number}_{self.licence_number}.shp')
            out_buffer = os.path.join(self.water_file.status_dir, f'{self.file_number}_{self.licence_number}_50m.shp')
        arcpy.Merge_management(inputs=lst_pods, output=out_shp)

        self.logger.info('Exporting pods to kml')
        for pod in lst_pods:
            out_kml = f'{out_shp[:-4]}_{pod.name}.kml'
            arcpy.LayerToKML_conversion(layer=pod, out_kmz_file=out_kml)

        self.logger.info('Creating status shapefile')
        
        arcpy.PairwiseBuffer_analysis(in_features=out_shp, out_feature_class=out_buffer, 
                                      buffer_distance_or_field='50 Meters', dissolve_option='ALL')
        self.status_shape = out_buffer

    def get_layer_and_count(self, src_lyr:str, out_lyr:str, sql:str) -> tuple:
        temp_lyr = os.path.join(self.temb_gdb, 'temp_lyr')
        arcpy.analysis.Select(in_features=src_lyr, out_feature_class=temp_lyr, where_clause=sql)
        lyr_count = int(arcpy.GetCount_management(in_rows=temp_lyr).getOutput(0))

        if lyr_count == 0:
            temp_lyr = None
        return lyr_count, temp_lyr
    
    def get_admin_intersects(self, in_lyr:str, file_number:str) -> None:
        self.logger.info('Getting administrative boundary information')
        arcpy.SelectLayerByLocation_management(in_layer=self.lyr_regions, 
                                               overlap_type='INTERSECT',select_features=in_lyr)
        with arcpy.da.SearchCursor(self.lyr_regions, 'REGION_NAME') as s_cursor:
            for row in s_cursor:
                str_region = str(row[0].replace(' Natural Resource Region', '')).lower()
                break
        arcpy.SelectLayerByLocation_management(in_layer=self.lyr_precincts, 
                                               overlap_type='INTERSECT', select_features=in_lyr)
        str_water_district = 'NONE'
        str_water_precinct = 'NONE'
        with arcpy.da.SearchCursor(self.lyr_precincts, ['DISTRICT_NAME', 'PRECINCT_NAME']) as s_cursor:
            for row in s_cursor:
                str_water_district = row[0].upper()
                str_water_precinct = row[1].upper()
                break

        arcpy.SelectLayerByLocation_management(in_layer=self.lyr_districts, 
                                               overlap_type='INTERSECT', select_features=in_lyr)
        str_land_district = 'NONE'
        with arcpy.da.SearchCursor(self.lyr_districts, ['LAND_DISTRICT_NAME']) as s_cursor:
            for row in s_cursor:
                str_land_district = row[0].upper()
                break

        arcpy.SelectLayerByLocation_management(in_layer=self.lyr_watersheds, 
                                               overlap_type='INTERSECT', select_features=in_lyr)
        str_watershed = 'NONE'
        with arcpy.da.SearchCursor(self.lyr_watersheds, ['WATER_LICENSING_WATERSHED_NAME']) as s_cursor:
            for row in s_cursor:
                str_watershed = row[0].upper()
                break

        arcpy.SelectLayerByLocation_management(in_layer=self.lyr_mapsheet, 
                                               overlap_type='INTERSECT', select_features=in_lyr)
        str_mapsheet = 'NONE'
        with arcpy.da.SearchCursor(self.lyr_mapsheet, ['MAP_TILE_DISPLAY_NAME']) as s_cursor:
            for row in s_cursor:
                str_mapsheet = row[0].upper()
                break

        self.water_file.region = str_region
        self.water_file.water_district = str_water_district
        self.water_file.water_precinct = str_water_precinct
        self.water_file.land_district = str_land_district
        self.water_file.watershed = str_watershed
        self.water_file.mapsheet = str_mapsheet

        self.logger.info(
            f'File {file_number} is in the following administrative boundaries:\n'
            f'   Natural Resource Region: {str_region}\n'
            f'   Water District:          {str_water_district}\n'
            f'   Water Precinct:          {str_water_precinct}\n'
            f'   Land District:           {str_land_district}\n'
            f'   Watershed:               {str_watershed}\n'
            f'   Mapsheet:                {str_mapsheet}'
            )



class WaterFileInfo:
    def __init__(self) -> None:
        self.file_number = ''
        self.pod_numbers = []
        self.pid_numbers = []
        self.mineral_numbers = []
        self.well_tag_numbers = []
        self.range_numbers = []
        self.su_numbers = []
        self.stu_cias = []
        self.temp_pods = []
        self.lst_pod = []
        self.cl_number = []
        self.int_pods_bcgw = 0
        self.region = None
        self.land_district = ''
        self.water_district = ''
        self.water_precinct = ''
        self.watershed = ''
        self.mapsheet = ''
        self.out_gdb = None
        self.out_dir = None
        self.status_dir = None
        self.shape_dir = None
        self.out_aprx = None
        self.works_extent = None
        self.full_extent = None

class DataSource:
    def __init__(self, src_lyr:str=None, src_flds:list=[]) -> None:
        self.src_lyr = src_lyr
        self.src_flds = src_flds

if __name__ == '__main__':
    run_app()
