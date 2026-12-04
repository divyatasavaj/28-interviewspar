export const bookingStatuses=['invited','awaiting_assignment','offered','declined','scheduled','in_progress','correction_requested','evaluated','reviewed','cancelled','no_show'];

export function bookingFiltersFromSearch(search='') {
  const params=new URLSearchParams(search),offset=Number(params.get('offset'));
  return {q:(params.get('q') || '').slice(0,120),status:bookingStatuses.includes(params.get('status'))?params.get('status'):'all',
    sort:params.get('sort')==='newest'?'newest':'upcoming',offset:Number.isSafeInteger(offset) && offset>=0 && offset<=100000?offset:0};
}

export function bookingListPath(path,filters) {
  if(!path)return null;
  return path+(path.includes('?')?'&':'?')+new URLSearchParams({
    q:filters.q,status:filters.status,sort:filters.sort,offset:String(filters.offset),limit:'25',
  });
}
