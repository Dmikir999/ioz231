import { monthShift, weekNavigationTarget } from './domain.mjs';

const firstOfMonth = day => day.slice(0,7) + '-01';

export function selectDay(state, selected) {
 return {...state, selected, viewMonth:state.expanded ? state.viewMonth : firstOfMonth(selected)};
}

export function browseWeek(state, delta, today) {
 return selectDay(state, weekNavigationTarget(state.selected, delta, today));
}

export function showSelectedMonth(state, expanded) {
 return {...state, expanded, viewMonth:firstOfMonth(state.selected)};
}

export function browseMonth(state, delta, today) {
 const viewMonth=monthShift(state.viewMonth,delta);
 const monthTarget=firstOfMonth(today)===viewMonth ? today : viewMonth;
 return {...state, viewMonth, selected:state.detailed ? state.selected : monthTarget};
}

export function followToday(state, previousToday, today) {
 if(state.expanded || state.selected!==previousToday)return state;
 return selectDay(state,today);
}
