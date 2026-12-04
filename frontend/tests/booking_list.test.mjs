import test,{before,after} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {createServer} from 'vite';
import {bookingFiltersFromSearch,bookingListPath} from '../src/utils/recruitmentListings.js';
import {recruitmentView} from '../src/utils/recruitmentNavigation.js';

let server,BookingPagination,BookingFilters,RouteErrorBoundary;
before(async()=>{
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'});
  ({BookingPagination,BookingFilters}=await server.ssrLoadModule('/src/components/recruitment/BookingList.jsx'));
  ({RouteErrorBoundary}=await server.ssrLoadModule('/src/components/RouteScreen.jsx'));
});
after(async()=>{await server?.close();});

test('booking searches encode text and preserve participant role and page',()=>{
  const path=bookingListPath('/my-bookings?role=interviewer',{q:'A&B + APIs',status:'scheduled',sort:'upcoming',offset:125});
  const params=new URL('http://local'+path).searchParams;
  assert.equal(params.get('role'),'interviewer');
  assert.equal(params.get('q'),'A&B + APIs');
  assert.equal(params.get('offset'),'125');
  assert.equal(params.get('status'),'scheduled');
  assert.equal(params.get('limit'),'25');
  assert.equal(bookingListPath(null,{}),null);
});

test('mixed-role accounts retain work home while participant links remain available',()=>{
  assert.equal(recruitmentView(null,{organizations:[{}],bookings:[],has_active_candidate_bookings:true}),'organizations');
  assert.equal(recruitmentView('inbox',{organizations:[{}],bookings:[],has_active_candidate_bookings:true}),'inbox');
  assert.equal(recruitmentView(null,{bookings:[],has_interviewer_bookings:true}),'professional');
});

test('next-step links and back navigation restore the relevant interview filter',()=>{
  const filters=bookingFiltersFromSearch('?view=organizations&stage=interviews&status=evaluated&q=Aanya&sort=newest&offset=25');
  const path=bookingListPath('/organizations/company/bookings',filters);
  const query=new URL('http://local'+path).searchParams;
  assert.equal(query.get('status'),'evaluated');
  assert.equal(query.get('q'),'Aanya');
  assert.equal(query.get('offset'),'25');
  assert.deepEqual(bookingFiltersFromSearch('?status=unknown&offset=-10&sort=bad'),{q:'',status:'all',sort:'upcoming',offset:0});
});

test('pagination exposes older results and disables unavailable pages',()=>{
  const props={filters:{offset:125},setFilters:()=>{},resource:{data:{total:237,items:Array(25),has_more:true}}};
  const html=renderToStaticMarkup(createElement(BookingPagination,props));
  assert.match(html,/126–150 of 237 interviews/);
  assert.doesNotMatch(html,/disabled/);
  const first=renderToStaticMarkup(createElement(BookingPagination,{...props,filters:{offset:0},resource:{data:{total:0,items:[],has_more:false}}}));
  assert.equal((first.match(/disabled=""/g)||[]).length,2);
  assert.match(first,/0 interviews/);
});

test('filters offer full-result progress searches and upcoming sorting',()=>{
  const html=renderToStaticMarkup(createElement(BookingFilters,{filters:{q:'',status:'all',sort:'upcoming'},setFilters:()=>{}}));
  assert.match(html,/Search interviews/);
  assert.match(html,/All interviews/);
  assert.match(html,/Upcoming first/);
  assert.doesNotMatch(html,/loaded interviews/);
});

test('route failures offer an explicit reload and home recovery',()=>{
  const boundary=new RouteErrorBoundary({});boundary.state={failed:true};
  const html=renderToStaticMarkup(boundary.render());
  assert.match(html,/This screen could not load/);
  assert.match(html,/Reload screen/);
  assert.match(html,/href="\/"/);
});
