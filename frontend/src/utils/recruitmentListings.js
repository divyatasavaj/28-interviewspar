export const bookingStatuses=['invited','awaiting_assignment','offered','declined','scheduled','in_progress','correction_requested','evaluated','reviewed','cancelled','no_show'];

export function bookingListPath(path,filters) {
  if(!path)return null;
  return path+(path.includes('?')?'&':'?')+new URLSearchParams({
    q:filters.q,status:filters.status,sort:filters.sort,offset:String(filters.offset),limit:'25',
  });
}
