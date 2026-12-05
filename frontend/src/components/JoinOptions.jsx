import { Link } from 'react-router-dom';
import UiIcon from './UiIcon';
import { registrationPath } from '../utils/registration';
import '../styles/join-options.css';

const options = [
  {role:'learner', title:'Student / Candidate', tone:'coral', icon:'chat', description:'Practice your skills or attend interviews from a company or college.', action:'Join as a candidate'},
  {role:'company', title:'Company', tone:'blue', icon:'file', description:'Create openings, post interview work, and review candidates.', action:'Register your company'},
  {role:'college', title:'College', tone:'mint', icon:'chart', description:'Connect with companies, manage students, and track placement progress.', action:'Register your college'},
  {role:'interviewer', title:'Interviewer', tone:'lilac', icon:'mic', description:'Share your expertise, get verified, and apply for interview work.', action:'Become an interviewer'},
];

export default function JoinOptions() {
  return <section className="join-options" id="join" aria-labelledby="join-heading">
    <div className="join-options-heading"><div><p className="section-kicker">Choose your place</p><h2 id="join-heading">Practice, hire, or conduct interviews.</h2></div><p>Start with your role. We’ll guide you through the right setup.</p></div>
    <div className="join-options-grid">{options.map(option=><Link key={option.role} className="join-option" data-tone={option.tone} to={registrationPath(option.role)}>
      <span className="join-option-icon"><UiIcon name={option.icon}/></span><h3>{option.title}</h3><p>{option.description}</p><span className="text-action">{option.action}<UiIcon name="arrow"/></span>
    </Link>)}</div>
    <p className="join-options-note"><UiIcon name="shield"/>Company, college, and interviewer profiles require platform verification before approved activities are available.</p>
  </section>;
}
