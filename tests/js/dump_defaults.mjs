// Prints a model built from the panel factories, so Python tests can validate it.
import * as M from "../../custom_components/simple_cover_plan/frontend/model.js";

const model = M.newModel();
const cover = M.newCover("cover.example", "Example");
cover.orientation = "S";
model.covers.push(cover);
const group = M.newGroup("Group");
group.members.push(cover.id);
model.groups.push(group);
for (const type of M.PLAN_TYPES) {
  const plan = M.newPlan(type, type);
  if (type === "protection") plan.conditions[0].sensor = "sensor.example";
  if (type === "sun") plan.conditions.push(M.newCondition("sensor.example", ">=", 20));
  model.plans.push(plan);
}
const schedule = model.plans[0];
schedule.rows.weekend = M.newTimeRow("20:00", "08:30");
schedule.rows.school_holidays = { start: { sun: "sunset", offset: -30, earliest: "16:00" }, end: { time: "08:30" } };
model.assignments.push(M.newAssignment({ kind: "house", id: "" }, schedule.id));
model.assignments.push(M.newAssignment({ kind: "group", id: group.id }, model.plans[1].id));
const none = M.newAssignment({ kind: "cover", id: cover.id }, null);
none.slot = "sun";
model.assignments.push(none);
console.log(JSON.stringify(model));
