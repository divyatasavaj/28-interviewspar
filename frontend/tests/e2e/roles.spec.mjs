import {test,expect} from '@playwright/test';

const roles=[
  ['student','/dashboard','Prepare for your next interview'],
  ['candidate','/dashboard','Prepare for your next interview'],
  ['company','/recruitment?view=organizations','Company hiring'],
  ['interviewer','/recruitment?view=professional','Interviewer workspace'],
  ['college','/recruitment?view=organizations','College placements'],
  ['admin','/recruitment?view=admin','Platform administration'],
];
async function login(page,role){
  await page.goto('/login');
  await page.getByLabel('Email',{exact:true}).fill(role+'@example.com');
  await page.getByLabel('Password',{exact:true}).fill('Practice123');
  await page.getByRole('button',{name:'Log In',exact:true}).click();
  await expect(page).not.toHaveURL(/\/login$/);
}

for(const [role,path,heading] of roles){
  test(role+' can log in and reach the correct workspace',async({page})=>{
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await login(page,role);
    if(!page.url().endsWith(path))await page.goto(path);
    if(role==='student' || role==='candidate'){
      await expect(page.locator('h1')).toBeVisible();
      await expect(page.getByRole('link',{name:/Resume interview|Start practice|Practice coding/i}).first()).toBeVisible();
    }else{
      await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible();
      await expect(page.getByRole('region',{name:'Your next steps'})).toBeVisible();
    }
    await expect(page.locator('vite-error-overlay')).toHaveCount(0);
    await expect(page.getByRole('complementary',{name:'Demo workspace'})).toHaveCount(0);
    await expect(page.getByRole('button',{name:/switch.*account/i})).toHaveCount(0);
    expect(errors).toEqual([]);
    await page.reload();
    await expect(page).not.toHaveURL(/\/login$/);
  });
}

test('college previews errors then confirms a valid import',async({page})=>{
  await login(page,'college');
  await page.getByText('Add students to your roster',{exact:true}).click();
  await page.getByText('Import students from CSV',{exact:true}).click();
  await page.getByLabel('Student CSV content').fill('name,email\nOne,bad-email\nTwo,same@example.com\nThree,same@example.com');
  await page.getByRole('button',{name:'Preview students',exact:true}).click();
  await expect(page.getByRole('heading',{name:'1 ready · 2 errors',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:/Confirm .* invitations/})).toHaveCount(0);
  await page.getByLabel('Student CSV content').fill('name,email\nCI Student One,ci.one@example.com\nCI Student Two,ci.two@example.com');
  await page.getByRole('button',{name:'Preview students',exact:true}).click();
  await expect(page.getByRole('heading',{name:'2 ready · 0 errors',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Confirm 2 invitations',exact:true}).click();
  await expect(page.getByText(/Created 2 placement invitations/).first()).toBeVisible();
});

test('learner can change future employer sharing from My interviews',async({page})=>{
  await login(page,'student');
  await page.goto('/recruitment?view=inbox');
  await expect(page.getByRole('heading',{name:'My college placement participation',exact:true})).toBeVisible();
  const choice=page.getByRole('checkbox',{name:'Allow future referrals to this college’s employer partners'});
  await choice.uncheck();
  await page.getByRole('button',{name:'Save sharing choice',exact:true}).click();
  await expect(page.getByText('Employer-sharing choice saved.',{exact:false}).first()).toBeVisible();
  await page.reload();
  await expect(choice).not.toBeChecked();
});

test('admin can check readiness and reminder settings without changing providers',async({page})=>{
  await login(page,'admin');
  await page.getByRole('button',{name:'Settings & records',exact:true}).click();
  await page.getByText('Service readiness & monitoring',{exact:true}).click();
  await page.getByRole('button',{name:'Check services',exact:true}).click();
  await expect(page.getByText('Database reachable; transactional recruitment is available.',{exact:true})).toBeVisible();
  await page.getByText('Request timing & reminders',{exact:true}).click();
  await expect(page.getByLabel('Response target (days)')).toHaveValue('7');
  await expect(page.getByText('Test mode · Real payments disabled',{exact:true})).toBeVisible();
});

test('company next-step links filter interviews and keep context after opening one',async({page})=>{
  await login(page,'company');
  await page.getByRole('link',{name:/Candidates to book \(/}).click();
  await expect(page).toHaveURL(/stage=interviews/);
  await expect(page.getByLabel('Filter progress')).toHaveValue('awaiting_assignment');
  await page.getByRole('button',{name:'Book accepted interview work',exact:true}).first().click();
  await expect(page.getByText('Your next step',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Close details',exact:true}).click();
  await expect(page.getByLabel('Filter progress')).toHaveValue('awaiting_assignment');
  await page.reload();
  await expect(page.getByLabel('Filter progress')).toHaveValue('awaiting_assignment');
});

test('interviewer can find availability without losing their assignment workspace',async({page})=>{
  await login(page,'interviewer');
  await page.getByRole('button',{name:'Profile & availability',exact:true}).click();
  await page.getByText('Manage availability',{exact:true}).click();
  await expect(page.getByRole('button',{name:'Replace availability windows',exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading',{name:'Interviewer profile & availability',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'My interviews',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Assigned interviews',exact:true})).toBeVisible();
});

test('company can share its scorecard and preview the complete work budget',async({page})=>{
  await login(page,'company');
  await page.getByRole('button',{name:/1 Choose a role/}).click();
  await expect(page.getByRole('region',{name:'Company evaluation scorecard'})).toBeVisible();
  await page.getByRole('button',{name:'Post interview work',exact:true}).click();
  await page.getByText('Post interview work',{exact:true}).click();
  await expect(page.getByLabel('Hiring role and evaluation scorecard')).not.toHaveValue('');
  await page.getByLabel('Number of candidate interviews').fill('2');
  await page.getByLabel('Offered compensation per interview (INR)').fill('500');
  await expect(page.getByText(/Total offered compensation:.*1,000/)).toBeVisible();
  await expect(page.getByRole('heading',{name:'Scorecard shared with every applicant',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Publish interview work',exact:true})).toBeVisible();
});

test('interviewer sees the posted pay and evaluation criteria before applying',async({page})=>{
  await login(page,'interviewer');
  await page.getByRole('button',{name:'Find work',exact:true}).click();
  await expect(page.getByText(/per interview.*total offered compensation/).first()).toBeVisible();
  await page.getByText('Evaluation criteria and interview instructions',{exact:true}).first().click();
  await expect(page.getByRole('region',{name:'Company evaluation scorecard'}).first()).toBeVisible();
  await expect(page.getByText('This work is allocated to you.',{exact:true})).toBeVisible();
});

test('account security and privacy review remain in existing pages',async({page})=>{
  await login(page,'candidate');
  await page.goto('/account?tab=profile');
  await expect(page.getByRole('heading',{name:'Two-step sign-in',exact:true})).toBeVisible();
  await page.goto('/privacy/requests');
  await page.getByLabel('What would you like help with?').selectOption('deletion');
  await page.getByLabel('Briefly describe the request').fill('Please review deletion of this synthetic CI account.');
  await page.getByRole('button',{name:'Send private request',exact:true}).click();
  await page.getByRole('button',{name:'Review deletion plan',exact:true}).click();
  await expect(page.getByText(/Private records to remove:/)).toBeVisible();
  // Do not confirm destructive deletion as part of a UI smoke test.
  await expect(page.getByRole('button',{name:'Complete confirmed account deletion'})).toHaveCount(0);
});
