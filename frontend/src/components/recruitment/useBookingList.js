import {useSearchParams} from 'react-router-dom';
import {bookingFiltersFromSearch,bookingListPath} from '../../utils/recruitmentListings';
import {useResource} from './useRecruitmentResource';

export function useBookingList(path,revision) {
  const [params,setParams]=useSearchParams();
  const filters=bookingFiltersFromSearch(params.toString());
  function setFilters(update) {
    const next=typeof update==='function'?update(filters):update;
    setParams(current=>{
      for(const key of ['q','status','sort','offset']) {
        if(next[key] && next[key]!=='all' && next[key]!=='upcoming')current.set(key,String(next[key]));
        else current.delete(key);
      }
      return current;
    },{replace:true});
  }
  const resource=useResource(bookingListPath(path,filters),revision);
  return {resource,filters,setFilters};
}
