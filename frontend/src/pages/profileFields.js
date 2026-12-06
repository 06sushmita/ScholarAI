const YES_NO = [["true", "Yes"], ["false", "No"]];
const CATEGORIES = ["OPEN", "EWS", "SC", "ST", "OBC", "SBC", "SEBC", "VJ_A", "NT_B", "NT_C", "NT_D", "OTHER"].map((c) => [c, c.replace("_", "-")]);

export const PROFILE_SECTIONS = [
  { title: "Personal", fields: [
    { name: "full_name", label: "Full name", required: true },
    { name: "date_of_birth", label: "Date of birth", type: "date" },
    { name: "gender", label: "Gender", options: [["female", "Female"], ["male", "Male"], ["transgender", "Transgender"], ["prefer_not_to_say", "Prefer not to say"]] },
  ] },
  { title: "Residence", fields: [
    { name: "state", label: "State" },
    { name: "district", label: "District" },
    { name: "taluka", label: "Taluka" },
    { name: "domicile_maharashtra", label: "Maharashtra domicile", options: YES_NO },
  ] },
  { title: "Category & income", fields: [
    { name: "category", label: "Category", options: CATEGORIES },
    { name: "subcategory", label: "Sub-category", hint: "If applicable" },
    { name: "religion", label: "Religion", hint: "Optional; some minority schemes use it" },
    { name: "annual_family_income", label: "Annual family income (₹)", type: "number" },
    { name: "disability", label: "Person with disability", options: YES_NO },
    { name: "disability_percentage", label: "Disability percentage", type: "number" },
  ] },
  { title: "Education", fields: [
    { name: "education_level", label: "Education level", options: [["pre_matric", "Pre-matric"], ["ssc", "SSC (10th)"], ["hsc", "HSC (12th)"], ["iti", "ITI"], ["diploma", "Diploma"], ["undergraduate", "Undergraduate"], ["postgraduate", "Postgraduate"], ["doctorate", "Doctorate"], ["other", "Other"]] },
    { name: "course", label: "Course" },
    { name: "institution", label: "Institution" },
    { name: "university", label: "University" },
    { name: "admission_year", label: "Admission year", type: "number" },
    { name: "academic_year", label: "Academic year", placeholder: "2026-27" },
    { name: "current_year_of_study", label: "Current year of study", type: "number" },
    { name: "admission_type", label: "Admission type", options: [["cap", "CAP (centralised)"], ["institute_level", "Institute level"], ["management", "Management quota"], ["other", "Other"]] },
    { name: "previous_exam_percentage", label: "Previous exam %", type: "number", step: "0.01" },
    { name: "gap_years", label: "Gap years", type: "number" },
    { name: "hostel_resident", label: "Living in hostel", options: YES_NO },
  ] },
];

const ALL = PROFILE_SECTIONS.flatMap((s) => s.fields);
const NUMBER_FIELDS = new Set(ALL.filter((f) => f.type === "number").map((f) => f.name));
const BOOL_FIELDS = new Set(ALL.filter((f) => f.options === YES_NO).map((f) => f.name));

export const toForm = (profile) =>
  Object.fromEntries(ALL.map((f) => {
    const v = profile?.[f.name];
    return [f.name, v === null || v === undefined ? "" : String(v)];
  }));

// "" means unknown -> null. On update every field is sent so clearing a field really clears it.
export const fromForm = (form, isUpdate) => {
  const out = {};
  ALL.forEach(({ name }) => {
    const raw = (form[name] ?? "").trim();
    let v = raw === "" ? null : raw;
    if (v !== null && NUMBER_FIELDS.has(name)) v = Number(v);
    if (v !== null && BOOL_FIELDS.has(name)) v = v === "true";
    if (v !== null || isUpdate) out[name] = v;
  });
  if (isUpdate && out.full_name === null) delete out.full_name;
  return out;
};
