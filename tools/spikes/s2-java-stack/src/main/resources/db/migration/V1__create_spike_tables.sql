create table spike_conversations (
    id bigserial primary key,
    user_name varchar(200) not null,
    created_at timestamptz not null default now()
);
insert into spike_conversations (user_name) values ('spike-admin');
