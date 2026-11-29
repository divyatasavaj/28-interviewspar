import {useState} from 'react';
import {bookingListPath} from '../../utils/recruitmentListings';
import {useResource} from './useRecruitmentResource';

export function useBookingList(path,revision) {
  const [filters,setFilters]=useState({q:'',status:'all',sort:'upcoming',offset:0});
  const resource=useResource(bookingListPath(path,filters),revision);
  return {resource,filters,setFilters};
}
