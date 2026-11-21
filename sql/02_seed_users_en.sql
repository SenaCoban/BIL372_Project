-- SmartAir demo users (English). Hash format: sha256$s<user_id>$sha256(salt+password)
-- Logins: admins -> admin123 | demo@smartair.com -> demo123 | other customers -> customer123
INSERT INTO app_user (user_id, first_name, last_name, email, phone, password_hash, account_type, registered_at) VALUES
(1, 'Admin', 'SmartAir', 'admin@smartair.com', '+905301110001', 'sha256$s1$f769f6450ba0efa1f45a898a42c691f9110d9f9e3ca365ffa50318795c7682bf', 'admin', '2024-01-10'),
(2, 'Emily', 'Carter', 'emily.carter@smartair.com', '+905301110002', 'sha256$s2$88e702c4dc7c8efdca182b0686df8283f8630cdbef678e2c07d561f590e6e905', 'admin', '2024-01-15'),
(3, 'Daniel', 'Brooks', 'daniel.brooks@smartair.com', '+905301110003', 'sha256$s3$cfd8417a374a1016e47ff35318d2c6a0333982725ab3dd15828868849ab1fe6a', 'admin', '2024-02-01'),
(4, 'Olivia', 'Hayes', 'olivia.hayes@smartair.com', '+905301110004', 'sha256$s4$d3b4c02edbc44d17611d310fab4cf8b8a70e0deae66e6a9d505dfe09bf500c5a', 'admin', '2024-02-20'),
(5, 'Marcus', 'Reed', 'marcus.reed@smartair.com', '+905301110005', 'sha256$s5$dd89fa2091d1ce228e2cb5ad6300835c6e1fe9da6f3e64ab4fbeaafcc0cd7df6', 'admin', '2024-03-05'),
(6, 'Demo', 'User', 'demo@smartair.com', '+905302220006', 'sha256$s6$5ac8048c550e6a792226cf1977360800c5d284434fe43291aea6ff669833a2f8', 'customer', '2024-03-15'),
(7, 'James', 'Wilson', 'james.wilson@example.com', '+905302220007', 'sha256$s7$6b584269ab02cd5c694245b17ae13ea4ce028b27e4d78e966f292cf29494cf9e', 'customer', '2024-04-02'),
(8, 'Sophia', 'Turner', 'sophia.turner@example.com', '+905302220008', 'sha256$s8$06259264679b70fd4b160fd1391b6cf23ff324d8c3699b2fb4655d6c7105f2fa', 'customer', '2024-04-18'),
(9, 'Liam', 'Anderson', 'liam.anderson@example.com', '+905302220009', 'sha256$s9$ce8c4d4e3b3710ee84cb6b5213c49eccb197821a4990bb4b1f2fed4e58fe910e', 'customer', '2024-05-07'),
(10, 'Emma', 'Thompson', 'emma.thompson@example.com', '+905302220010', 'sha256$s10$d2448662eb8c7001f2621836d767e797450794ea846a511715997174cd4c4ccf', 'customer', '2024-05-29'),
(11, 'Noah', 'Martinez', 'noah.martinez@example.com', '+905302220011', 'sha256$s11$02b383219886e4a0950f606b22e41b142d4af900e021f3348fb6c748eeb974d2', 'customer', '2024-06-11'),
(12, 'Ava', 'Collins', 'ava.collins@example.com', '+905302220012', 'sha256$s12$22dc84c6235a1a89e087360209c2d66c815998db6b2abd6e8e6f0d0376f7c715', 'customer', '2024-07-03'),
(13, 'Ethan', 'Parker', 'ethan.parker@example.com', '+905302220013', 'sha256$s13$ba8d7e20b755f3fb2cfd8c27c0da51b826d6ae21b030eecf4b6fb73d6c814f89', 'customer', '2024-07-25'),
(14, 'Mia', 'Stewart', 'mia.stewart@example.com', '+905302220014', 'sha256$s14$ebb1d32cd023cc2cee4bf4b0f3b0559358fac06cf23869317c18ce2a82c83170', 'customer', '2024-08-14');

-- Keep the SERIAL sequence in sync after inserting explicit ids:
SELECT setval(pg_get_serial_sequence('app_user','user_id'), (SELECT MAX(user_id) FROM app_user));
