'''
Author: Mark McGirrX
Purpose:    This is the "CALL ROUTINE" for the universal overlap tool.  It takes all the input 
            arguments from the tool interface and builds a list out of them.  It then invokes the
            Universal_Overlap_Tool (revolt) and passes in that list. 

            The universal_overlap_tool (revolt) takes an input featureclass, from either a geodatabase or a shape file
            which can be a point line or polygon and overlays it with all the files specified 
            in an analysis_type spreadsheet.
            It generate an XLS file of all the overlaps and creates a small overlap map for each
            of the overlap types.
            
Date: Feb 2014

Arguments: argv[1] = featureclass to analyze
           argv[2] = create subreports on this field inthe above featureclass
           argv[3] = the type of analysis to run.  This is a pick list of xls spreadsheets stored on the P: drive
           argv[4] = an xls file the you can use for inputs if you don't want one of the ones from the pick list
           argv[5] = header information to print on the output xls file
           argv[6] = header information to print on the output xls file
           argv[7] = header information to print on the output xls file
           argv[8] = header information to print on the output xls file
           arcv[9] = boolean if you want the individual subreports to be on the same page, or different xls tabs
           arcv[10] = path to create the output xls in if not in same directory as the input featureclass
           arcv[11] = boolean if you want report fields to be split onto multile lines of the xls



Outputs:    The universal_overlap_tool creates an xls file of all the overlaps,
            listing details of each type of overlap, and producing
            maps to view each of the overlaps in.

Dependencies: MUST BE RUN IN ArcGIS PRO


History:
----------------------------------------------------------------------------------------------
Date: 
Author: 
Modification: 
'----------------------------------------------------------------------------------'

''' 


#===============================================================================
# Import system modules, corporate tools library, universal_overlap_tool.
#===============================================================================
#import sys, string, os, time,win32com.client,datetime,win32api,arcpy, csv
import sys, string, os, time, datetime, arcpy, csv, subprocess, keyring


#stop
message = "Now Running " + str(sys.argv[0])

# import the statusing tool
# sys.path.append(r'\\GISWHSE.ENV.GOV.BC.CA\WHSE_NP\corp\script_whse\python\Utility_Misc\Ready\statusing_tools_arcpro\beta')
sys.path.append(r'\\GISWHSE.ENV.GOV.BC.CA\WHSE_NP\corp\script_whse\python\Utility_Misc\Ready\statusing_tools_arcpro\Scripts')
import universal_overlap_tool_arcpro as revolt
import create_bcgw_sde_connection as connect_bcgw
import config

class UOT_Setup:
    def __init__(self, fc, xlsx, bcgw) -> None:
        pass

        #Check to ensure Advanced licencing has been applied.
        advStatus = ["Available", "AlreadyInitialized"]
        if arcpy.CheckProduct("ArcInfo") not in advStatus:
            msg = 'ArcGIS Pro Advanced license not available. Set license to "Advanced" and try again'
            arcpy.AddError(msg)
            sys.exit()

        arcpy.AddMessage("======================================================================")

        #===============================================================================
        # Set empty variables in case the passed in arguments are no longer needed.
        # Not all of these are used in the PRO version, but some blanks will be
        # passed into the universal overlap tool as place holders. 
        #===============================================================================
        ''' This sets up some empty variables that the system will need
            if the reading_arguments section further down fails.
        '''
        self.input_feature_class = fc                       
        self.sub_reports_on_this_field = ""                      
        self.xls_file1_overlap_to_run_from_dropdown_list = os.path.join(r'\\Giswhse.env.gov.bc.ca\whse_np\corp\script_whse\python\Utility_Misc\Ready\statusing_tools_arcpro\statusing_input_spreadsheets',str(xlsx))
        self.xls_file1_overlap_to_run_from_user_specified = ""   
        self.report_header_line1 = ""                            
        self.report_header_line2 = ""                            
        self.report_header_line3 = ""                            
        self.report_header_line4 = ""                            
        self.sub_reports_on_seperate_sheets = ""                 
        self.directory_to_store_output = ""                      
        self.summary_fields_on_seperate_lines = ""               
        self.dont_overwrite_existing_data = ""               
        self.xls_file2_overlap_to_add_for_autostatus_region = "" 
        self.red_report_header_disclaimer = ""                   
        self.suppress_map_creation = ""                                               
        self.region = ""
        self.crown_file_number = ""
        self.disposition_number = ""
        self.parcel_number = ""
        self.run_as_fcbc = ""
        self.aprx_path = ""
        self.add_maps_to_current = ""

        os.environ['SDE_FILE_PATH'] = bcgw

        #update directory_to_store_output if not explicitly provided by user in tool
        try:
            if self.directory_to_store_output != "#" and self.directory_to_store_output != "":
                if not os.path.exists(self.directory_to_store_output):
                    try:
                        os.makedirs(self.directory_to_store_output)
                    except:
                        arcpy.AddError("The Output Folder Directory Does Not Exist and Could Not Be Created")
                        sys.exit()
            # Output directory set to where the input shapefile/feature class resides
            else:
                desc = arcpy.Describe(self.input_feature_class)
                gis_data_types = ["ShapeFile", "FeatureLayer", "FeatureClass"]
                if desc.dataType in gis_data_types:
                    analyize_this_featureclass = desc.catalogPath
                else:
                    arcpy.AddError(desc.dataType)
                directory_to_store_output = revolt.get_fc_directory_name(str(analyize_this_featureclass))
        except Exception as e:
            arcpy.AddWarning(e)
            sys.exit()



        #Check RAAD connection
        raad = os.path.join(bcgw, "WHSE_ARCHAEOLOGY.RAAD_TFM_SITE")
        try:
            arcpy.MakeFeatureLayer_management(raad, "RAAD_lyr")
        except arcpy.ExecuteError as e:
            arcpy.AddWarning(f"Unable to connect to RAAD data")

        arcpy.AddMessage("======================================================================")


        #===========================================================================
        # Populate the overlay criteria list.  This list will be passed in by the
        # tool interface if your are running it that way.
        #===========================================================================
        self.revolt_criteria_to_pass = []
        self.revolt_criteria_to_pass.append(self.input_feature_class)  
        self.revolt_criteria_to_pass.append(self.sub_reports_on_this_field)
        self.revolt_criteria_to_pass.append(self.xls_file1_overlap_to_run_from_dropdown_list) 
        self.revolt_criteria_to_pass.append(self.xls_file1_overlap_to_run_from_user_specified)   
        self.revolt_criteria_to_pass.append(self.report_header_line1)
        self.revolt_criteria_to_pass.append(self.report_header_line2)     
        self.revolt_criteria_to_pass.append(self.report_header_line3)     
        self.revolt_criteria_to_pass.append(self.report_header_line4)      
        self.revolt_criteria_to_pass.append(self.sub_reports_on_seperate_sheets)      
        self.revolt_criteria_to_pass.append(self.directory_to_store_output)        
        self.revolt_criteria_to_pass.append(self.summary_fields_on_seperate_lines)      
        self.revolt_criteria_to_pass.append(self.dont_overwrite_existing_data)
        self.revolt_criteria_to_pass.append(self.xls_file2_overlap_to_add_for_autostatus_region)
        self.revolt_criteria_to_pass.append(self.red_report_header_disclaimer)
        self.revolt_criteria_to_pass.append(self.suppress_map_creation)
        self.revolt_criteria_to_pass.append(self.region)
        self.revolt_criteria_to_pass.append(self.crown_file_number)
        self.revolt_criteria_to_pass.append(self.disposition_number)
        self.revolt_criteria_to_pass.append(self.parcel_number)
        self.revolt_criteria_to_pass.append(self.run_as_fcbc)
        self.revolt_criteria_to_pass.append(self.add_maps_to_current)
        #------------------------------------------------------------------------------   

    def run_revolt(self):

        arcpy.AddMessage('About to launch the revolt tool')
        #===============================================================================
        # Call the universal overlap tool 
        #===============================================================================
        # Call the Revolt_Universal_Overlap_Tool 
        arcpy.AddMessage("---------------------------------------------------")
        arcpy.AddMessage("Passing Control on to Revolt Universal Overlap Tool")
        arcpy.AddMessage("---------------------------------------------------")

        overlapObj = revolt.revolt_tool()
        overlapObj.run_revolt_tool(self.revolt_criteria_to_pass)
#------------------------------------------------------------------------------ 

# try:
#     if directory_to_store_output != "#" and directory_to_store_output != "":
#         project_path = 'explorer  ' + directory_to_store_output
#     elif output_dir_same_as_input != "false":
#         project_path = 'explorer  ' + os.path.dirname(input_feature_class)
#     else:
#         current_aprx = arcpy.mp.ArcGISProject("CURRENT")
#         home_folder = current_aprx.homeFolder
#         project_path = 'explorer  ' + home_folder
#     subprocess.Popen(project_path)
# except:
#     pass