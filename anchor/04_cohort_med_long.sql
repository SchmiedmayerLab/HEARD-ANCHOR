--
-- This source file is part of the HEARD-ANCHOR open-source project
--
-- SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
--
-- SPDX-License-Identifier: MIT
--

-- Medication long table: every pharmacy order of a cohort patient that maps to
-- one of the CKM medication classes (antihypertensive, antidiabetic, lipid
-- lowering, antiplatelet, tobacco cessation), labelled with ckm_med_class.
-- Classes are matched on the therapeutic and pharmacologic class names, with
-- a fallback on the medication description.
-- Inputs:  ${SOURCE_DATASET}.pharmacy, ${WORK_DATASET}.cohort_base
-- Output:  ${WORK_DATASET}.cohort_med_long

CREATE OR REPLACE TABLE `${PROJECT_ID}.${WORK_DATASET}.cohort_med_long` AS
SELECT p.pat_map_id, p.med_description, p.pharm_class_name, p.thera_class_name,
  p.order_time, p.start_time, p.end_time, p.discon_time, p.order_status, p.order_class,
  p.ordering_mode, p.route, p.sig,
  CASE
    WHEN REGEXP_CONTAINS(LOWER(COALESCE(p.thera_class_name,p.pharm_class_name,'')), r'(angiotensin.?converting|ace.?inhibit|angiotensin.?ii.?recept|angiotensin receptor|beta.?adrenergic block|beta.?block|calcium channel block|thiazide|loop diuretic|potassium.?sparing|aldosterone receptor|direct renin|alpha.?adrenergic block|centrally.?acting antihyper|vasodilator|antihypertensive)')
      OR REGEXP_CONTAINS(LOWER(COALESCE(p.med_description,'')), r'(lisinopril|enalapril|ramipril|benazepril|captopril|fosinopril|quinapril|perindopril|trandolapril|losartan|valsartan|irbesartan|candesartan|olmesartan|telmisartan|azilsartan|atenolol|metoprolol|propranolol|carvedilol|bisoprolol|labetalol|nebivolol|amlodipine|nifedipine|felodipine|diltiazem|verapamil|hydrochlorothiazide|chlorthalidone|indapamide|furosemide|bumetanide|torsemide|spironolactone|eplerenone)') THEN 'antihypertensive'
    WHEN REGEXP_CONTAINS(LOWER(COALESCE(p.thera_class_name,p.pharm_class_name,'')), r'(biguanide|sulfonylurea|insulin|dipeptidyl peptidase|dpp.?4|sodium.?glucose|sglt.?2|glucagon.?like peptide|glp.?1|thiazolidinedione|meglitinide|alpha.?glucosidase|amylin|antidiabetic|hypoglycemic|antihyperglycemic)')
      OR REGEXP_CONTAINS(LOWER(COALESCE(p.med_description,'')), r'(metformin|glipizide|glyburide|glimepiride|sitagliptin|saxagliptin|linagliptin|alogliptin|empagliflozin|canagliflozin|dapagliflozin|ertugliflozin|liraglutide|semaglutide|dulaglutide|exenatide|lixisenatide|tirzepatide|pioglitazone|rosiglitazone|insulin|repaglinide|nateglinide|acarbose)') THEN 'antidiabetic'
    WHEN REGEXP_CONTAINS(LOWER(COALESCE(p.thera_class_name,p.pharm_class_name,'')), r'(hmg.?coa reductase|statin|bile acid sequest|cholesterol absorpt|pcsk9|fibric acid|fibrate|niacin|nicotinic acid|omega.?3|antilipemic|antihyperlipidemic|hypolipidemic)')
      OR REGEXP_CONTAINS(LOWER(COALESCE(p.med_description,'')), r'(atorvastatin|simvastatin|rosuvastatin|pravastatin|lovastatin|fluvastatin|pitavastatin|ezetimibe|alirocumab|evolocumab|fenofibrate|gemfibrozil|cholestyramine|colesevelam|colestipol|icosapent)') THEN 'lipid_lowering'
    WHEN REGEXP_CONTAINS(LOWER(COALESCE(p.thera_class_name,p.pharm_class_name,'')), r'(antiplatelet|adenosine diphosphate.?recept|p2y12|platelet aggreg)')
      OR REGEXP_CONTAINS(LOWER(COALESCE(p.med_description,'')), r'(clopidogrel|prasugrel|ticagrelor|cangrelor|dipyridamole)') THEN 'antiplatelet'
    WHEN REGEXP_CONTAINS(LOWER(COALESCE(p.thera_class_name,p.pharm_class_name,'')), r'(smoking cessation|nicotine recept)')
      OR REGEXP_CONTAINS(LOWER(COALESCE(p.med_description,'')), r'(varenicline|^nicotine|^bupropion.*(zyban|smoking))') THEN 'tobacco_cessation'
    ELSE NULL
  END AS ckm_med_class
FROM `${PROJECT_ID}.${SOURCE_DATASET}.pharmacy` p
INNER JOIN `${PROJECT_ID}.${WORK_DATASET}.cohort_base` c ON p.pat_map_id = c.pat_map_id
WHERE p.order_time IS NOT NULL AND (
    REGEXP_CONTAINS(LOWER(COALESCE(p.thera_class_name,'')), r'(angiotensin|ace.?inhibit|beta.?block|calcium channel|diuretic|aldosterone|renin|biguanide|sulfonylurea|insulin|peptidase|dpp|sodium.?glucose|sglt|glucagon|glp|thiazolidine|meglitinide|alpha.?glucosidase|amylin|hmg.?coa|statin|bile acid|cholesterol absorpt|pcsk9|fibric|fibrate|niacin|omega.?3|antilipemic|hypolipidemic|antihypertensive|antidiabetic|antiplatelet|p2y12|smoking cessation|nicotine recept|alpha.?adrenergic|centrally.?acting|vasodilator)')
 OR REGEXP_CONTAINS(LOWER(COALESCE(p.pharm_class_name,'')), r'(angiotensin|ace.?inhibit|beta.?block|calcium channel|diuretic|aldosterone|renin|biguanide|sulfonylurea|insulin|peptidase|sodium.?glucose|sglt|glucagon|glp|thiazolidine|meglitinide|hmg.?coa|statin|bile acid|cholesterol absorpt|pcsk9|fibric|fibrate|niacin|omega.?3|antiplatelet|p2y12|smoking cessation|nicotine)')
 OR REGEXP_CONTAINS(LOWER(COALESCE(p.med_description,'')), r'(lisinopril|enalapril|ramipril|benazepril|losartan|valsartan|irbesartan|candesartan|olmesartan|telmisartan|atenolol|metoprolol|propranolol|carvedilol|bisoprolol|amlodipine|nifedipine|diltiazem|verapamil|hydrochlorothiazide|chlorthalidone|furosemide|spironolactone|metformin|glipizide|glyburide|glimepiride|sitagliptin|empagliflozin|canagliflozin|dapagliflozin|liraglutide|semaglutide|dulaglutide|insulin|pioglitazone|atorvastatin|simvastatin|rosuvastatin|pravastatin|lovastatin|ezetimibe|alirocumab|evolocumab|fenofibrate|gemfibrozil|clopidogrel|prasugrel|ticagrelor|varenicline|nicotine)') );
