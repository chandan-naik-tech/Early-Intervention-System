-- Write your SQL here, save the file, then press Ctrl+Shift+B to run it.
-- Lines starting with -- are comments and are ignored.

select name
from users
where id = 1;

select id, name, role, email from users where role = 'faculty';

-- Remove the -- in front of a line to run a change:
-- update users set name = 'Prof. Nair K' where id = 2;
-- alter table users add column designation text;
select * from assignments where id=1;